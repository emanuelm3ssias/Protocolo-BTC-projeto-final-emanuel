"""
main.py
=======
Ponto de entrada da aplicação "A Figurinha Surpresa".

Serve o frontend estático e expõe 3 endpoints da API:
  POST /api/create-invoice  → Cria invoice Lightning via Cashu Mint
  GET  /api/check-payment   → Verifica se a invoice foi paga
  POST /api/reveal           → Confirma pagamento (mint tokens) e sorteia figurinha
"""

import random
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from config import settings
from services.cashu_service import (
    CashuServiceError,
    InvoiceStatus,
    MintQuote,
    create_mint_quote,
    check_mint_quote_status,
    mint_tokens,
    serialize_cashu_token,
)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("figurinha-surpresa")

app = FastAPI(
    title="A Figurinha Surpresa",
    description="Micropagamento Lightning via Cashu Ecash para revelar figurinhas raras da Copa 2026",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve arquivos estáticos (HTML, CSS, JS, imagens)
app.mount("/static", StaticFiles(directory="static"), name="static")

# ---------------------------------------------------------------------------
# Estado em memória
# ---------------------------------------------------------------------------

# Armazena quotes criados para validação posterior { quote_id: MintQuote }
active_quotes: dict[str, MintQuote] = {}

# Quotes já revelados (trava de compra única por quote)
revealed_quotes: set[str] = set()

# ---------------------------------------------------------------------------
# Schemas de Request/Response
# ---------------------------------------------------------------------------


class InvoiceResponse(BaseModel):
    quote_id: str
    payment_request: str
    amount_sats: int


class PaymentStatusResponse(BaseModel):
    paid: bool
    status: str


class RevealResponse(BaseModel):
    sticker_id: int
    player_name: str
    country: str
    image_url: str
    token: str
    num_proofs: int


class ErrorResponse(BaseModel):
    detail: str


# ---------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------


@app.get("/")
async def root():
    """Redireciona para o frontend."""
    return FileResponse("static/index.html")


@app.post("/api/create-invoice", response_model=InvoiceResponse)
async def create_invoice():
    """
    Cria uma invoice Lightning de 50 sats via Cashu Mint.
    Retorna o quote_id e o payment_request (BOLT11) para exibir o QR Code.
    """
    try:
        quote = create_mint_quote(settings.paywall_amount_sats)
    except CashuServiceError as e:
        logger.error(f"Erro ao criar invoice: {e}")
        raise HTTPException(status_code=502, detail=str(e))

    # Armazena o quote para uso posterior
    active_quotes[quote.quote_id] = quote
    logger.info(f"Invoice criada: quote_id={quote.quote_id}, amount={quote.amount_sats} sats")

    return InvoiceResponse(
        quote_id=quote.quote_id,
        payment_request=quote.payment_request,
        amount_sats=quote.amount_sats,
    )


@app.get("/api/check-payment/{quote_id}", response_model=PaymentStatusResponse)
async def check_payment(quote_id: str):
    """
    Verifica se a invoice Lightning foi paga consultando o Cashu Mint.
    O frontend faz polling nesta rota a cada 3 segundos.
    """
    try:
        status = check_mint_quote_status(quote_id)
    except CashuServiceError as e:
        logger.error(f"Erro ao verificar pagamento: {e}")
        raise HTTPException(status_code=502, detail=str(e))

    paid = status in (InvoiceStatus.PAID, InvoiceStatus.ISSUED)
    return PaymentStatusResponse(paid=paid, status=status.value)


@app.post("/api/reveal/{quote_id}", response_model=RevealResponse)
async def reveal_sticker(quote_id: str):
    """
    Após pagamento confirmado:
    1. Verifica se o quote já foi revelado (trava de compra única)
    2. Minta os tokens Ecash (prova criptográfica de pagamento via BDHKE)
    3. Sorteia aleatoriamente 1 das 5 figurinhas raras
    4. Retorna os dados da figurinha sorteada
    """
    # Trava de compra única
    if quote_id in revealed_quotes:
        raise HTTPException(
            status_code=409,
            detail="Esta figurinha já foi revelada. Cada compra permite apenas uma revelação.",
        )

    # Verifica se o quote existe e está pago
    quote = active_quotes.get(quote_id)
    if quote is None:
        # Tenta recriar o quote a partir do ID para verificar status
        try:
            status = check_mint_quote_status(quote_id)
        except CashuServiceError:
            raise HTTPException(status_code=404, detail="Quote não encontrado")

        if status not in (InvoiceStatus.PAID, InvoiceStatus.ISSUED):
            raise HTTPException(status_code=402, detail="Pagamento ainda não confirmado")

        # Cria um MintQuote mínimo para mintar
        quote = MintQuote(
            quote_id=quote_id,
            payment_request="",
            amount_sats=settings.paywall_amount_sats,
            status=status,
        )
    else:
        # Verifica status atualizado
        try:
            status = check_mint_quote_status(quote_id)
        except CashuServiceError as e:
            raise HTTPException(status_code=502, detail=str(e))

        if status not in (InvoiceStatus.PAID, InvoiceStatus.ISSUED):
            raise HTTPException(status_code=402, detail="Pagamento ainda não confirmado")

    # Minta os tokens Ecash (executa o BDHKE completo)
    token_str = ""
    num_proofs = 0
    try:
        proofs = mint_tokens(quote)
        num_proofs = len(proofs)
        token_str = serialize_cashu_token(proofs)
        logger.info(
            f"Tokens mintados com sucesso: {num_proofs} proofs, "
            f"total={sum(p.amount for p in proofs)} sats"
        )
    except CashuServiceError as e:
        # Se o status é ISSUED, os tokens já foram mintados anteriormente
        # Isso pode acontecer se o Mint já marcou como ISSUED
        if "already issued" in str(e).lower() or "issued" in str(e).lower():
            logger.warning(f"Tokens já emitidos para quote {quote_id}, prosseguindo com revelação")
        else:
            logger.error(f"Erro ao mintar tokens: {e}")
            raise HTTPException(status_code=502, detail=str(e))

    # Marca como revelado
    revealed_quotes.add(quote_id)

    # Sorteia 1 das 5 figurinhas
    sticker = random.choice(settings.stickers)

    logger.info(f"Figurinha revelada: {sticker['name']} ({sticker['country']})")

    return RevealResponse(
        sticker_id=sticker["id"],
        player_name=sticker["name"],
        country=sticker["country"],
        image_url=sticker["image"],
        token=token_str,
        num_proofs=num_proofs,
    )


# ---------------------------------------------------------------------------
# Execução direta
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
