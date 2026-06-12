from pydantic import BaseModel, ConfigDict, Field


class InputNewsItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    company_name: str = Field(min_length=1, max_length=255)
    location: str = Field(min_length=1, max_length=255)
    industry: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=20000)
    source_url: str = Field(min_length=1)
    published_at: str = Field(min_length=1)


class AnalysisRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    news: list[InputNewsItem] = Field(min_length=1, max_length=100)
