class ToYouGenError(Exception):
    """
    Base exception for all application-level errors.
    """
    exit_code = 1

    def __init__(self, message: str):
        super().__init__(message)