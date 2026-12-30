import logging


def set_up_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for noisy in ("httpx", "httpx2", "google_genai"):  # they log full addresses
        logging.getLogger(noisy).setLevel(logging.WARNING)
