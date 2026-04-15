from pydantic import BaseModel, ConfigDict, field_validator


class UserCreate(BaseModel):
    email: str
    password: str
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v):
        """Simple email validation (allows system emails like system@brain.test)"""
        if '@' not in v or not v.split('@')[1]:
            raise ValueError('Invalid email format')
        return v.lower()


class UserLogin(BaseModel):
    email: str
    password: str
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v):
        """Simple email validation (allows system emails like system@brain.test)"""
        if '@' not in v or not v.split('@')[1]:
            raise ValueError('Invalid email format')
        return v.lower()


class RefreshRequest(BaseModel):
    refresh_token: str


class RevokeRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: int
    email: str

    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    user: UserResponse
    access_token: str
    refresh_token: str
    token_type: str