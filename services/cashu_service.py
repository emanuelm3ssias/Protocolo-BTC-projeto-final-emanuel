"""
services/cashu_service.py
=========================
Camada responsável por toda a comunicação com o Mint Cashu e pela
criptografia do protocolo BDHKE (Blind Diffie-Hellman Key Exchange),
o esquema de assinaturas cegas Chaumianas usado pelo Cashu (NUT-00).

Fluxo implementado (NUT-04 — Minting):
  1. create_mint_quote()  → Solicita invoice Lightning ao Mint
  2. check_mint_quote_status() → Verifica se o invoice foi pago
  3. mint_tokens() → Gera outputs cegos, envia ao Mint, recebe
     assinaturas cegas e faz o unblinding para obter Proofs válidos

A matemática da curva elíptica secp256k1 e o protocolo BDHKE foram
implementados manualmente para fins acadêmicos (disciplina Protocolo
Bitcoin — UnB/MIT).
"""

from __future__ import annotations

import enum
import hashlib
import json
import base64
import secrets as pysecrets
from dataclasses import dataclass
from typing import Optional

import httpx
from pydantic import BaseModel

from config import settings

# =============================================================================
# MODELS (Pydantic) — Estruturas de dados do protocolo Cashu
# =============================================================================


class InvoiceStatus(str, enum.Enum):
    """Estados possíveis de um mint quote (NUT-04)."""
    UNPAID = "UNPAID"
    PAID = "PAID"
    ISSUED = "ISSUED"
    ERROR = "ERROR"


class MintQuote(BaseModel):
    """Resposta do Mint ao solicitar uma invoice Lightning."""
    quote_id: str
    payment_request: str  # Invoice BOLT11
    amount_sats: int
    status: InvoiceStatus = InvoiceStatus.UNPAID
    expiry: Optional[int] = None


class BlindedMessage(BaseModel):
    """Output cego enviado ao Mint para assinatura (NUT-00)."""
    amount: int
    id: str       # keyset_id
    B_: str       # Ponto cego em hex comprimido


class BlindSignature(BaseModel):
    """Assinatura cega retornada pelo Mint."""
    amount: int
    id: str
    C_: str       # Assinatura cega em hex comprimido


class Proof(BaseModel):
    """Prova de pagamento — token Ecash válido após unblinding."""
    amount: int
    id: str       # keyset_id
    secret: str   # Segredo original
    C: str        # Assinatura válida (unblinded)


# =============================================================================
# CURVA ELÍPTICA secp256k1 E PROTOCOLO BDHKE (NUT-00)
# =============================================================================
# Implementação manual da aritmética de curva elíptica para fins acadêmicos.
# Parâmetros da curva secp256k1 (y² = x³ + 7 mod p):

_P = 0xFFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFE_FFFFFC2F
_N = 0xFFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFE_BAAEDCE6_AF48A03B_BFD25E8C_D0364141
_GX = 0x79BE667E_F9DCBBAC_55A06295_CE870B07_029BFCDB_2DCE28D9_59F2815B_16F81798
_GY = 0x483ADA77_26A3C465_5DA4FBFC_0E1108A8_FD17B448_A6855419_9C47D08F_FB10D4B8
_G = (_GX, _GY)

DOMAIN_SEPARATOR = b"Secp256k1_HashToCurve_Cashu_"

Point = tuple[int, int]  # (x, y) em coordenadas afins


def _inv_mod(a: int, m: int) -> int:
    """Inverso modular via exponenciação de Fermat."""
    return pow(a, m - 2, m)


def _point_add(p1: Optional[Point], p2: Optional[Point]) -> Optional[Point]:
    """Soma de dois pontos na curva elíptica (coordenadas afins)."""
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None  # Ponto no infinito
    if p1 == p2:
        lam = (3 * x1 * x1) * _inv_mod(2 * y1, _P) % _P
    else:
        lam = (y2 - y1) * _inv_mod((x2 - x1) % _P, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)


def _point_mul(k: int, point: Point) -> Optional[Point]:
    """Multiplicação escalar via double-and-add."""
    k = k % _N
    result: Optional[Point] = None
    addend: Optional[Point] = point
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def _lift_x_even_y(x: int) -> Optional[Point]:
    """Recupera um ponto da curva a partir da coordenada x (y par)."""
    if x >= _P:
        return None
    y_sq = (pow(x, 3, _P) + 7) % _P
    y = pow(y_sq, (_P + 1) // 4, _P)
    if (y * y) % _P != y_sq:
        return None
    if y % 2 != 0:
        y = _P - y
    return (x, y)


def _point_to_compressed_hex(point: Point) -> str:
    """Serializa ponto em formato comprimido (02/03 + x)."""
    x, y = point
    prefix = "02" if y % 2 == 0 else "03"
    return prefix + format(x, "064x")


def _compressed_hex_to_point(hex_str: str) -> Point:
    """Desserializa ponto de formato comprimido."""
    prefix = hex_str[0:2]
    x = int(hex_str[2:], 16)
    point = _lift_x_even_y(x)
    if point is None:
        raise ValueError("Ponto inválido na curva secp256k1")
    if prefix == "03":
        px, py = point
        point = (px, _P - py)
    return point


def hash_to_curve(secret: bytes) -> Point:
    """
    Hash-to-curve determinístico (NUT-00).
    Mapeia um segredo arbitrário para um ponto válido da curva secp256k1.
    Usa o domínio separador 'Secp256k1_HashToCurve_Cashu_' conforme a spec.
    """
    msg_hash = hashlib.sha256(DOMAIN_SEPARATOR + secret).digest()
    counter = 0
    while counter < 2**16:
        candidate_x_bytes = hashlib.sha256(
            msg_hash + counter.to_bytes(4, "little")
        ).digest()
        point = _lift_x_even_y(int.from_bytes(candidate_x_bytes, "big"))
        if point is not None:
            return point
        counter += 1
    raise RuntimeError("Não foi possível mapear o segredo para um ponto da curva")


@dataclass
class BlindingData:
    """Dados de cegamento que o cliente precisa guardar para o unblinding."""
    secret: str
    r: int  # Fator de cegamento aleatório


def blind_secret(secret: str) -> tuple[str, BlindingData]:
    """
    Cega um segredo para enviar ao Mint (etapa de blinding do BDHKE).
    
    B_ = Y + r*G  onde Y = hash_to_curve(secret)
    
    Retorna: (B_ em hex comprimido, dados de cegamento)
    """
    y_point = hash_to_curve(secret.encode("utf-8"))
    r = pysecrets.randbelow(_N - 1) + 1
    r_g = _point_mul(r, _G)
    b_blind = _point_add(y_point, r_g)
    assert b_blind is not None
    return _point_to_compressed_hex(b_blind), BlindingData(secret=secret, r=r)


def unblind_signature(c_blind_hex: str, blinding: BlindingData, mint_pubkey_hex: str) -> str:
    """
    Remove o cegamento da assinatura do Mint (etapa de unblinding do BDHKE).
    
    C = C_ - r*K  onde K é a chave pública do Mint para aquele denominação
    
    O resultado C é a assinatura válida que prova o pagamento.
    """
    c_blind = _compressed_hex_to_point(c_blind_hex)
    k_pub = _compressed_hex_to_point(mint_pubkey_hex)
    r_k = _point_mul(blinding.r, k_pub)
    neg_r_k = (r_k[0], (_P - r_k[1]) % _P) if r_k else None
    c_point = _point_add(c_blind, neg_r_k)
    assert c_point is not None
    return _point_to_compressed_hex(c_point)


def split_amount_into_denominations(amount: int) -> list[int]:
    """
    Decompõe um valor em potências de 2 (denominações do Cashu).
    Ex: 50 → [2, 16, 32]  (pois 2 + 16 + 32 = 50)
    """
    denominations = []
    power = 0
    remaining = amount
    while remaining > 0:
        if remaining & 1:
            denominations.append(1 << power)
        remaining >>= 1
        power += 1
    return denominations


# =============================================================================
# CLIENTE HTTP DO MINT — Comunicação REST com o Cashu Mint (NUT-04)
# =============================================================================


class CashuServiceError(Exception):
    """Erro genérico na comunicação com o Mint."""
    pass


def _client() -> httpx.Client:
    """Cria um cliente HTTP configurado para o Mint."""
    return httpx.Client(
        base_url=settings.mint_url,
        timeout=settings.http_timeout_seconds,
    )


def create_mint_quote(amount_sats: int) -> MintQuote:
    """
    Solicita uma invoice Lightning ao Mint (NUT-04, etapa 1).
    
    POST /v1/mint/quote/bolt11 { amount, unit }
    → { quote, request (bolt11), state, expiry }
    """
    try:
        with _client() as client:
            resp = client.post(
                "/v1/mint/quote/bolt11",
                json={"amount": amount_sats, "unit": settings.mint_unit},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise CashuServiceError(f"Falha ao criar cobrança no mint: {exc}") from exc

    return MintQuote(
        quote_id=data["quote"],
        payment_request=data["request"],
        amount_sats=amount_sats,
        status=InvoiceStatus(data.get("state", "UNPAID")),
        expiry=data.get("expiry"),
    )


def check_mint_quote_status(quote_id: str) -> InvoiceStatus:
    """
    Verifica o status de pagamento de uma invoice no Mint (NUT-04).
    
    GET /v1/mint/quote/bolt11/{quote_id}
    → { state: "UNPAID" | "PAID" | "ISSUED" }
    """
    try:
        with _client() as client:
            resp = client.get(f"/v1/mint/quote/bolt11/{quote_id}")
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise CashuServiceError(f"Falha ao consultar status: {exc}") from exc

    state = data.get("state", "UNPAID")
    try:
        return InvoiceStatus(state)
    except ValueError:
        return InvoiceStatus.ERROR


def get_active_keyset() -> tuple[str, dict[int, str]]:
    """
    Busca o keyset ativo do Mint (chaves públicas por denominação).
    
    GET /v1/keys → { keysets: [{ id, keys: { "1": "02...", "2": "03..." }, unit }] }
    
    Retorna: (keyset_id, { amount: pubkey_hex })
    """
    try:
        with _client() as client:
            resp = client.get("/v1/keys")
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise CashuServiceError(f"Falha ao buscar chaves do mint: {exc}") from exc

    keysets = data.get("keysets", [])
    if not keysets:
        raise CashuServiceError("Mint não retornou nenhum keyset ativo")

    # Filtra o keyset para a unidade configurada (sat)
    active = next((k for k in keysets if k.get("unit") == settings.mint_unit), None)
    if not active:
        active = keysets[0]

    keyset_id = active["id"]
    pubkeys = {int(amount): pub for amount, pub in active["keys"].items()}
    return keyset_id, pubkeys


def mint_tokens(quote: MintQuote) -> list[Proof]:
    """
    Minta tokens Ecash após pagamento confirmado (NUT-04, etapa 2).
    
    Fluxo completo do BDHKE:
    1. Decompõe o valor em denominações (potências de 2)
    2. Para cada denominação, gera um segredo e cega-o (blind)
    3. Envia os outputs cegos ao Mint
    4. Recebe as assinaturas cegas (blind signatures)
    5. Remove o cegamento (unblind) para obter Proofs válidos
    
    POST /v1/mint/bolt11 { quote, outputs }
    → { signatures: [{ amount, id, C_ }] }
    """
    keyset_id, pubkeys_by_amount = get_active_keyset()
    denominations = split_amount_into_denominations(quote.amount_sats)

    outputs: list[BlindedMessage] = []
    blindings: dict[str, BlindingData] = {}

    for amount in denominations:
        secret = pysecrets.token_hex(32)
        b_hex, blinding = blind_secret(secret)
        outputs.append(BlindedMessage(amount=amount, id=keyset_id, B_=b_hex))
        blindings[secret] = blinding

    try:
        with _client() as client:
            resp = client.post(
                "/v1/mint/bolt11",
                json={
                    "quote": quote.quote_id,
                    "outputs": [o.model_dump() for o in outputs],
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        err_msg = ""
        if hasattr(exc, "response") and exc.response is not None:
            err_msg = exc.response.text
        raise CashuServiceError(
            f"Falha ao mintar tokens: {exc}. Detalhes: {err_msg}"
        ) from exc

    signatures = [BlindSignature(**s) for s in data.get("signatures", [])]
    if len(signatures) != len(outputs):
        raise CashuServiceError("Mint retornou número inesperado de assinaturas")

    proofs = []
    for output, signature, (secret, blinding) in zip(
        outputs, signatures, blindings.items()
    ):
        mint_pubkey = pubkeys_by_amount.get(output.amount)
        if mint_pubkey is None:
            raise CashuServiceError(
                f"Mint não possui chave pública para amount={output.amount}"
            )
        unblinded_c = unblind_signature(signature.C_, blinding, mint_pubkey)
        proofs.append(
            Proof(
                amount=output.amount,
                id=keyset_id,
                secret=secret,
                C=unblinded_c,
            )
        )

    return proofs

def serialize_cashu_token(proofs: list[Proof]) -> str:
    """
    Transforma uma lista de Proofs em uma string de token Cashu V3 válida.
    """
    if not proofs:
        return ""
    
    token_dict = {
        "token": [
            {
                "mint": settings.mint_url,
                "proofs": [p.model_dump() for p in proofs]
            }
        ],
        "unit": settings.mint_unit
    }
    
    json_bytes = json.dumps(token_dict).encode("utf-8")
    b64_str = base64.urlsafe_b64encode(json_bytes).decode("utf-8")
    return f"cashuA{b64_str}"
