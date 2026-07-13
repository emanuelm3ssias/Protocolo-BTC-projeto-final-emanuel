"""
config.py
=========
Configurações centrais do projeto "A Figurinha Surpresa".
Carrega variáveis de ambiente do arquivo .env.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Configurações da aplicação."""

    # Cashu Mint
    mint_url: str = os.getenv("MINT_URL", "https://testnut.cashu.space")
    mint_unit: str = "sat"
    http_timeout_seconds: int = 15

    # Preço da figurinha surpresa em satoshis
    paywall_amount_sats: int = int(os.getenv("PAYWALL_AMOUNT_SATS", "50"))

    # Catálogo de figurinhas raras (será sorteada 1 aleatoriamente)
    stickers = [
        {"id": 1, "name": "Neymar Jr.", "country": "🇧🇷 Brasil", "image": "/static/img/figurinhas/Figurinha-Neymar.jpg"},
        {"id": 2, "name": "Jude Bellingham", "country": "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Inglaterra", "image": "/static/img/figurinhas/bellingham.png"},
        {"id": 3, "name": "Cristiano Ronaldo", "country": "🇵🇹 Portugal", "image": "/static/img/figurinhas/cristiano ronaldo.jpg"},
        {"id": 4, "name": "Erling Haaland", "country": "🇳🇴 Noruega", "image": "/static/img/figurinhas/haland.jpg"},
        {"id": 5, "name": "Harry Kane", "country": "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Inglaterra", "image": "/static/img/figurinhas/kane.jpg"},
        {"id": 6, "name": "Kylian Mbappé", "country": "🇫🇷 França", "image": "/static/img/figurinhas/mbappe.jpg"},
        {"id": 7, "name": "Lionel Messi", "country": "🇦🇷 Argentina", "image": "/static/img/figurinhas/messi.jpg"},
        {"id": 8, "name": "Vinícius Júnior", "country": "🇧🇷 Brasil", "image": "/static/img/figurinhas/vini jr.jpg"},
        {"id": 9, "name": "Vozinha", "country": "🇨🇻 Cabo Verde", "image": "/static/img/figurinhas/vozinha-caboverde.png"},
        {"id": 10, "name": "Lamine Yamal", "country": "🇪🇸 Espanha", "image": "/static/img/figurinhas/yamal.jpg"},
    ]


settings = Settings()
