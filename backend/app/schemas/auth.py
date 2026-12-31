from datetime import datetime
from typing import Annotated
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=150, pattern=r"^[^\p{Cc}]+$"
    ),
]
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    @field_validator("*", mode="before")
    @classmethod
    def valid_string(cls, value, info):
        if info.field_name == "remember" and isinstance(value, bool):
            return value
        if not isinstance(value, str) or "\0" in value:
            raise ValueError("Expected text.")
        value.encode("utf8")
        return value


class EmailInput(Input):
    email: str = Field(max_length=320)

    @field_validator("email")
    @classmethod
    def email_address(cls, value):
        try:
            return validate_email(
                value.strip(), check_deliverability=False, allow_smtputf8=False
            ).ascii_email.lower()
        except EmailNotValidError as exc:
            raise ValueError("Invalid email.") from exc


class Login(EmailInput):
    remember: bool = True
    password: SecretStr = Field(min_length=1, max_length=128)


class NewPassword(Input):
    password: Password
    confirm_password: Password

    @model_validator(mode="after")
    def matching(self):
        if (
            self.password != self.confirm_password
            or not self.password.get_secret_value().strip()
        ):
            raise ValueError("Passwords must match and cannot be blank.")
        return self


class Register(EmailInput, NewPassword):
    name: Name


class ProfileUpdate(EmailInput):
    name: Name
    current_password: SecretStr = Field(min_length=1, max_length=128)


class PasswordChange(NewPassword):
    current_password: SecretStr = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def changed(self):
        if self.password == self.current_password:
            raise ValueError("Choose a new password.")
        return self


class Profile(BaseModel):
    id: UUID
    name: str
    email: str
    created_at: datetime
    expires_at: datetime
