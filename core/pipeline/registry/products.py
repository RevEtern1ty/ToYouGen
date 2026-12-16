"""List the product choices accepted by the pipeline."""

DEFAULT_PRODUCT = "text"
SUPPORTED_PRODUCTS = (DEFAULT_PRODUCT, "etsy", "video", "all")


def supported_pipeline_products() -> tuple[str, ...]:
    return SUPPORTED_PRODUCTS
