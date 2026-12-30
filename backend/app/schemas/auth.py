from pydantic import BaseModel, Field


class CodeExchange(BaseModel):
    code: str = Field(max_length=200)
    code_verifier: str = Field(min_length=43, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
