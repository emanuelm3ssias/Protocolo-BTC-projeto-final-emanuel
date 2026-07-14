# ⚡ A Figurinha Surpresa — Copa do Mundo 2026

**Venda de colecionáveis digitais surpresa usando micropagamentos privados com Cashu Ecash.**

> Projeto Final da disciplina **Protocolo Bitcoin** (UnB)
> Aluno: Emanuel Messias

---

## 📋 Escopo do Projeto

Uma aplicação web minimalista que vende uma única figurinha rara da Copa do Mundo 2026. O usuário realiza um micropagamento de **50 satoshis** via **Lightning Network** utilizando o protocolo de **Ecash Chaumiano (Cashu)**. Após a confirmação criptográfica do pagamento (blind signatures validadas via BDHKE), o sistema sorteia aleatoriamente 1 de 5 figurinhas raras e a revela ao usuário.

### Conceitos Acadêmicos Implementados

- **Cashu Ecash (NUT-00, NUT-04)**: Protocolo de dinheiro eletrônico com privacidade baseado em assinaturas cegas de David Chaum
- **BDHKE (Blind Diffie-Hellman Key Exchange)**: Implementação manual da criptografia de assinaturas cegas sobre a curva elíptica **secp256k1**
- **Lightning Network (BOLT11)**: Micropagamentos instantâneos via invoices Lightning geradas pelo Cashu Mint
- **Hash-to-Curve**: Mapeamento determinístico de segredos para pontos da curva secp256k1

---

## 🔗 Links Obrigatórios

- **[📹 Apresentação em Vídeo](https://unbbr-my.sharepoint.com/:v:/g/personal/232012983_aluno_unb_br/IQCVKKRai1LQT6bU2qRXLBJVAT5gRmLdMndoorZlq7dtmFc?e=S0cn4V)**
- **[📄 Artigo Web — GitHub Pages](https://emanuelm3ssias.github.io/Protocolo-BTC-projeto-final-emanuel/)**

---

## 📁 Estrutura do Repositório

```text
├── main.py                  # Ponto de entrada FastAPI (rotas da API)
├── config.py                # Configurações via variáveis de ambiente
├── .env.example             # Template de configuração
├── .gitignore               # Regras do Git
├── requirements.txt         # Dependências mínimas (5 pacotes)
├── README.md                # Este arquivo
├── docs/                    # Artigo explicativo (hospedado no GitHub Pages)
├── static/
│   ├── index.html           # Frontend único (HTML/CSS/JS vanilla)
│   └── img/                 # Imagens das figurinhas
│       ├── mystery.svg      # Figurinha misteriosa (pré-revelação)
│       ├── sticker-1.png    # Figurinha rara #1
│       ├── sticker-2.png    # Figurinha rara #2
│       ├── sticker-3.png    # Figurinha rara #3
│       ├── sticker-4.png    # Figurinha rara #4
│       └── sticker-5.png    # Figurinha rara #5
└── services/
    └── cashu_service.py     # Serviço Cashu: BDHKE + comunicação com o Mint
```

---

## 🚀 Como Executar

### Pré-requisitos

- Python 3.11+

### 1. Clone o repositório

```bash
git clone https://github.com/emanuelm3ssias/Protocolo-BTC-projeto-final-emanuel.git
cd projeto-final-emanuel
```

### 2. Crie e ative o ambiente virtual

```bash
python -m venv venv

# Windows:
.\venv\Scripts\activate

# Linux/Mac:
source venv/bin/activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

### 4. Configure as variáveis de ambiente

```bash
cp .env.example .env
# Edite o .env se necessário (o padrão usa o Mint de testes: https://testnut.cashu.space)
```

### 5. Inicie o servidor

```bash
uvicorn main:app --reload
```

A aplicação estará disponível em **http://localhost:8000** 🎉

---

## 🔄 Fluxo de Funcionamento

```
┌──────────────────────────────────────────────────────────┐
│  1. Usuário acessa a página e vê a figurinha misteriosa  │
│  2. Clica em "Revelar Figurinha Rara — 50 Sats"         │
│  3. Backend gera invoice Lightning via Cashu Mint        │
│  4. QR Code é exibido para pagamento                     │
│  5. Usuário paga com qualquer wallet Lightning           │
│  6. Frontend faz polling ou confirmação manual           │
│  7. Backend executa BDHKE: blinding → mint → unblinding  │
│  8. Tokens Ecash (Proofs) são gerados como comprovante   │
│  9. Figurinha aleatória é revelada junto com o Recibo! 🎉│
│ 10. Botão é substituído por opção de nova compra         │
└──────────────────────────────────────────────────────────┘
```

---

## ⚙️ Configuração do `.gitignore`

> **Importante**: Certifique-se de que o arquivo `.gitignore` está configurado corretamente para não versionar arquivos sensíveis ou desnecessários:

```
.env                  # Variáveis de ambiente (contém configurações do Mint)
__pycache__/          # Cache do Python
venv/ / .venv/        # Ambiente virtual
.cashu/               # Dados da wallet Cashu
node_modules/         # Dependências Node (legado)
```

---

## 🛠️ Pilha Tecnológica

| Camada     | Tecnologia                    | Justificativa                                    |
|------------|-------------------------------|--------------------------------------------------|
| Backend    | **FastAPI** (Python 3.11+)    | Framework async leve e performático               |
| Frontend   | **HTML/CSS/JS** (Vanilla)     | Zero dependências de build, servido pelo FastAPI  |
| Pagamento  | **Cashu Ecash** (NUT-00/04)   | Micropagamentos privados via Lightning            |
| Criptografia | **BDHKE manual** (secp256k1)| Implementação acadêmica das assinaturas cegas     |
| Mint       | **Testnut** (cashu.space)     | Mint de testes público para desenvolvimento       |

---

## 📚 Referências

- [Cashu Protocol — Especificação NUT-00](https://github.com/cashubtc/nuts)
- [Cashu Protocol — NUT-04 (Minting)](https://github.com/cashubtc/nuts/blob/main/04.md)
- [David Chaum — Blind Signatures (1983)](https://www.hit.bme.hu/~buttyan/courses/BMEVIHIM219/2009/Chaum.BlindSigFor662662Untraceable662662662Payments.1662982.pdf)
- [secp256k1 — Parâmetros da Curva](https://en.bitcoin.it/wiki/Secp256k1)
- [BOLT11 — Lightning Invoice](https://github.com/lightning/bolts/blob/master/11-payment-encoding.md)
