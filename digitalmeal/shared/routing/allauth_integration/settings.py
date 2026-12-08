from enum import StrEnum

AUTH_SESSION_KEY = "auth_session"


class AuthContexts(StrEnum):
    DM_EDUCATION = "education"
    MY_DM = "my_dm"
