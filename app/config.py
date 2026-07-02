from pydantic import ConfigDict
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Ozon Automation Platform"
    app_version: str = "0.1.0"
    debug: bool = True
    auto_start_chrome_cdp: bool = False

    # Database
    database_url: str = "sqlite+aiosqlite:///" + str(Path(__file__).parent.parent / "data" / "ozon.db")

    # Ozon API
    ozon_api_key: str = ""      # OZON_API_KEY
    ozon_client_id: str = ""    # OZON_CLIENT_ID
    ozon_api_base: str = "https://api-seller.ozon.ru"
    ozon_api_transport: str = "httpx"  # httpx / curl / powershell
    ozon_api_proxy: str = ""           # Optional explicit proxy, e.g. http://127.0.0.1:10808
    ozon_api_ca_bundle: str = ""       # Optional CA bundle path for httpx transport

    # 1688采购 API
    ali_app_key: str = ""       # ALI_APP_KEY
    ali_app_secret: str = ""    # ALI_APP_SECRET
    ali_access_token: str = ""  # ALI_ACCESS_TOKEN
    ali_detail_provider: str = "disabled"  # disabled / official / idatariver
    ali_detail_country: str = "zh"
    ali_detail_api_key: str = ""  # Third-party 1688 detail API key
    ali_detail_base_url: str = "https://apiok.us/api/fbd7/item/detail/v1"
    ali_detail_timeout_seconds: float = 20.0

    # Yandex趋势 API
    yandex_client_id: str = ""   # YANDEX_CLIENT_ID
    yandex_client_secret: str = ""  # YANDEX_CLIENT_SECRET

    # Topvisor API (Yandex Wordstat 真实搜索量)
    topvisor_user_id: str = "498929"   # TOPVISOR_USER_ID
    topvisor_api_key: str = ""
    topvisor_base_url: str = "https://api.topvisor.com/v2"
    topvisor_project_id: int = 28492633  # TOPVISOR_PROJECT_ID (Ozon Keywords)

    # Animation API (Claude)
    claude_api_key: str = ""

    # MiniMax AI API (俄语本地化)
    minimax_api_url: str = "https://api.minimaxi.com/v1"
    minimax_api_key: str = ""
    minimax_model: str = "MiniMax-M3"

    # Feishu notification
    feishu_webhook_url: str = ""

    # Logistics tracking API
    tracking_api_key: str = ""        # 17track API Token
    kuaidi100_api_key: str = ""       # 快递100 API Key

    # VK/Telegram社媒趋势
    vk_access_token: str = ""         # VK API Token
    telegram_api_id: str = ""         # Telegram API ID
    telegram_api_hash: str = ""       # Telegram API Hash

    # 抖音/小红书爆款信号
    chanyima_key: str = ""            # 蝉妈妈API Key
    douyin_app_id: str = ""           # 抖音开放平台App ID
    douyin_app_secret: str = ""       # 抖音开放平台App Secret
    xiaohongshu_cookie: str = ""      # 小红书Cookie

    # PostgreSQL数据库（可选）
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "ozon_platform"
    postgres_user: str = "ozon"
    postgres_password: str = ""
    use_postgres: bool = False

    # Metabase数据看板
    metabase_url: str = ""
    metabase_api_key: str = ""

    # 企业微信推送
    wecom_corp_id: str = ""
    wecom_agent_id: str = ""
    wecom_agent_secret: str = ""
    wecom_webhook_url: str = ""

    # API Security
    api_auth_key: str = ""            # API认证密钥，为空则跳过认证
    cors_origins: str = "*"           # CORS允许域名，逗号分隔

    # Exchange rate API
    exchange_rate_api: str = "https://api.exchangerate-api.com/v4/latest/CNY"

    # CEL logistics defaults
    cel_default_channel: str = "economy"

    # Profit defaults
    default_exchange_rate_cny_rub: float = 12.5
    
    # Image processing configuration
    baidu_translation_api_key: str = ""
    baidu_translation_app_id: str = ""
    baidu_translation_enabled: bool = False
    
    openai_api_key: str = ""
    openai_image_model: str = "gpt-image-2"
    openai_image_enabled: bool = False
    
    image_translation_enabled: bool = False
    image_ai_generation_enabled: bool = False
    image_real_execution: bool = False  # Default: dry-run mode
    default_return_rate: float = 0.05
    default_exchange_loss: float = 0.02
    default_domestic_shipping_cny: float = 3.0
    default_packaging_cost_cny: float = 1.5

    # Profit model scoring thresholds
    profit_model_min_margin_rate: float = 20.0
    profit_model_min_profit_rub: float = 100.0
    profit_model_strong_margin_rate: float = 35.0
    profit_model_default_return_rate: float = 0.05
    profit_model_default_exchange_loss_rate: float = 0.02
    profit_model_default_domestic_shipping_cny: float = 3.0
    profit_model_default_packaging_cost_cny: float = 1.5
    profit_model_default_commission_rate: float = 0.12
    profit_model_strong_score: int = 100
    profit_model_acceptable_score: int = 80
    profit_model_weak_score: int = 30

    # 1688 cost scoring thresholds
    cost_score_min_plausible_cny: float = 0.5
    cost_score_max_plausible_cny: float = 300.0
    cost_score_selected_sku_score: int = 100
    cost_score_base_price_score: int = 85
    cost_score_range_mismatch_penalty: int = 20

    # SKU stability scoring thresholds
    sku_stability_full_evidence_score: int = 100
    sku_stability_base_price_fallback_score: int = 75
    sku_stability_price_spread_warning_ratio: float = 3.0
    sku_stability_warning_penalty: int = 15

    # Supplier stability scoring thresholds
    supplier_stability_full_evidence_score: int = 100
    supplier_stability_limited_evidence_score: int = 70
    supplier_stability_min_sales_count: int = 1
    supplier_stability_min_store_age_years: int = 1
    supplier_stability_min_repurchase_rate: float = 20.0
    supplier_stability_min_service_score: float = 4.0
    supplier_stability_min_on_time_shipping_rate: float = 95.0
    supplier_stability_min_positive_review_rate: float = 90.0
    supplier_stability_warning_penalty: int = 10

    # Ozon search volume scoring thresholds
    ozon_search_volume_strong_search_count: int = 3000
    ozon_search_volume_minimum_search_count: int = 300
    ozon_search_volume_strong_score: int = 100
    ozon_search_volume_acceptable_score: int = 80
    ozon_search_volume_weak_score: int = 40
    ozon_search_volume_missing_source_penalty: int = 20

    # Ozon competition scoring thresholds
    ozon_competition_low_seller_count: int = 40
    ozon_competition_max_seller_count: int = 120
    ozon_competition_low_competition_score: int = 100
    ozon_competition_acceptable_score: int = 80
    ozon_competition_saturated_score: int = 30
    ozon_competition_missing_source_penalty: int = 20

    # Ozon price-band scoring thresholds
    ozon_price_band_min_market_ratio: float = 0.60
    ozon_price_band_max_market_ratio: float = 1.40
    ozon_price_band_strong_min_ratio: float = 0.90
    ozon_price_band_strong_max_ratio: float = 1.10
    ozon_price_band_strong_score: int = 100
    ozon_price_band_acceptable_score: int = 80
    ozon_price_band_outlier_score: int = 30
    ozon_price_band_missing_source_penalty: int = 20

    # Ozon review-count and rating risk scoring thresholds
    ozon_review_risk_max_average_review_count: int = 1000
    ozon_review_risk_high_review_count: int = 500
    ozon_review_risk_strong_rating_pressure: float = 4.5
    ozon_review_risk_acceptable_rating_pressure: float = 4.0
    ozon_review_risk_opportunity_rating_ceiling: float = 3.9
    ozon_review_risk_low_risk_score: int = 100
    ozon_review_risk_acceptable_score: int = 80
    ozon_review_risk_high_risk_score: int = 40
    ozon_review_risk_missing_source_penalty: int = 20
    ozon_review_risk_public_min_sample_size: int = 3
    ozon_review_risk_missing_evidence_mode: str = "warn"

    # Blue-ocean composite scoring thresholds
    blue_ocean_minimum_weighted_score: int = 75
    blue_ocean_strong_weighted_score: int = 90
    blue_ocean_max_content_difficulty_score: int = 70
    blue_ocean_high_content_difficulty_score: int = 55
    blue_ocean_high_content_difficulty_penalty: int = 15
    blue_ocean_strong_score: int = 100
    blue_ocean_acceptable_score: int = 80
    blue_ocean_weak_score: int = 30

    # Composite risk scoring thresholds
    risk_score_low_risk_min_score: int = 85
    risk_score_medium_risk_min_score: int = 70
    risk_score_high_risk_min_score: int = 50
    risk_score_max_blocked_score: int = 30
    risk_score_evidence_gap_penalty: int = 20
    risk_score_warning_penalty: int = 5

    # 数据缓存配置
    data_cache_ttl: int = 900  # 缓存TTL(秒)，默认15分钟
    data_cache_max_size: int = 1000  # 最大缓存条数

    # Ozon commission rates by category
    ozon_commission_rates: dict = {
        "phone_case": 0.10,
        "electronics": 0.10,
        "home_goods": 0.12,
        "pet_supplies": 0.10,
        "clothing": 0.15,
        "shoes": 0.15,
        "accessories": 0.12,
        "sports": 0.10,
        "beauty": 0.12,
        "toys": 0.12,
        "auto_parts": 0.10,
        "default": 0.12,
    }

    # Profit strategy targets
    profit_targets: dict = {
        "traffic": {"min_rate": 0.15, "max_rate": 0.20, "label": "引流款"},
        "profit": {"min_rate": 0.30, "max_rate": 0.50, "label": "利润款"},
        "premium": {"min_rate": 0.50, "max_rate": 0.80, "label": "形象款"},
        "default_strategy": "profit",
    }

    # Alert thresholds
    alert_exchange_rate_change: float = 0.03   # 3% exchange rate swing
    alert_return_rate_spike: float = 0.5        # 50% increase in returns
    alert_stock_days: int = 14                   # low stock threshold
    alert_acos_threshold: float = 0.30          # 30% ACOS

    # Auto engine defaults
    auto_selection_categories: list = [
        ("宠物用品", "товары для животных"),
    ]
    auto_default_stock: int = 100
    auto_default_weight_kg: float = 0.5
    auto_default_category_id: int = 17028910


settings = Settings()
