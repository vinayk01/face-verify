from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str = "postgresql+psycopg2://face:face@localhost:5432/face"
    jwt_secret: str
    template_key: str  # Fernet key used to encrypt face templates

    # pipeline thresholds
    match_threshold: float = 0.40   # cosine similarity, buffalo_l
    min_det_score: float = 0.60
    min_face_px: int = 112
    min_blur_var: float = 0.0      # Laplacian variance
    min_yaw_delta: float = 0.18     # required nose shift (fraction of eye distance)
    max_neutral_yaw: float = 0.20   # first frame must be roughly frontal
    max_image_bytes: int = 5_000_000

    # abuse protection
    challenge_ttl_seconds: int = 120
    max_failed_attempts: int = 5
    lockout_minutes: int = 10


settings = Settings()
