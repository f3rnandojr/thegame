from beanie import Document


class Nationality(Document):
    name:     str
    code:     str
    flag_url: str = ""

    class Settings:
        name = "nationalities"
