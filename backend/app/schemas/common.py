from pydantic import AfterValidator, BaseModel, ConfigDict

# PostgreSQL text can't hold NUL characters.
no_nul = AfterValidator(lambda value: value.replace("\x00", ""))


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
