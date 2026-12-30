class LeoExError(Exception):
    status_code = 400
    message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message


class NotSignedIn(LeoExError):
    status_code = 401
    message = "Please sign in again."


class SignInExpired(LeoExError):
    message = "Sign-in expired. Please start again."


class ChatNotFound(LeoExError):
    status_code = 404
    message = "Chat not found."


class DifferentPage(LeoExError):
    status_code = 409
    message = "This chat is about a different page."


class ChatBusy(LeoExError):
    status_code = 409
    message = "LeoExAI is still answering in this chat."


class NothingToRetry(LeoExError):
    status_code = 409
    message = "There is nothing to retry."


class TooManyQuestions(LeoExError):
    status_code = 429
    message = "Too many questions in a minute. Wait a moment."
