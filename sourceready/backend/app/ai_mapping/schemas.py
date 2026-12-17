"""Request and response models for the /map API."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

MAX_SAMPLE_ROWS = 30  # profiler.ANALYSIS_ROWS: the rows the mapping looks at
NEW_COLUMN_TYPES = ["text", "number", "date", "boolean", "list"]

TransformType = Literal[
    "direct",            # copy the value as is
    "nested_path",       # read a nested field, e.g. profile.full_name
    "array_of_struct",   # a list of objects whose fields are renamed (see sub_fields)
    "struct",            # one object whose fields are renamed (see sub_fields)
    "split_string",      # a delimited string becomes an array
    "wrap_in_array",     # a single value becomes a one-element array
    "combine_fields",    # several source fields make one value
    "parse_date",        # a date/time that needs parsing or reformatting
    "other",             # anything else; described in `notes`
]


class SourceColumn(BaseModel):
    name: str
    type: Optional[str] = None
    description: Optional[str] = None


class MapRequest(BaseModel):
    source_name: str = Field(..., description="Name of the new source, e.g. zoominfo")
    sample_rows: List[Dict[str, Any]] = Field(
        ..., min_length=1, max_length=MAX_SAMPLE_ROWS,
        description=f"1 to {MAX_SAMPLE_ROWS} raw records from the source",
    )
    columns: Optional[List[SourceColumn]] = Field(
        None, description="Optional column list; worked out from sample_rows when left out"
    )

    @model_validator(mode="after")
    def fill_columns(self):
        if not self.columns:
            names: List[str] = []
            for row in self.sample_rows:
                for key in row:
                    if key not in names:
                        names.append(key)
            self.columns = [SourceColumn(name=n) for n in names]
        return self


class SubFieldMapping(BaseModel):
    dpd_field: str
    source_field: str


class ColumnMapping(BaseModel):
    dpd_column: str
    source_fields: List[str]
    transform: TransformType
    sub_fields: List[SubFieldMapping] = []
    notes: str = ""
    confidence: float
    reason: str


class UnmappedField(BaseModel):
    source_field: str
    reason: str


class NewColumn(BaseModel):
    """A DPD column to add, because no existing one holds this source field."""
    source_field: str
    name: str
    parent: str = ""  # an existing struct DPD column it goes inside, or "" for the top level
    type: Literal["text", "number", "date", "boolean", "list"]
    description: str
    reason: str = ""
    confidence: float = 0.5


class MapResponse(BaseModel):
    source_name: str
    model: str
    source_summary: str = Field("", description="What one record is, and how well the file fits profile data")
    looks_like_profiles: Optional[bool] = None
    mappings: List[ColumnMapping]
    new_columns: List[NewColumn] = []
    unmapped_source_fields: List[UnmappedField]
    unfilled_dpd_columns: List[str]
    needs_review: List[str]
    dropped: List[str] = Field(
        [], description="Proposals removed because they named an unknown DPD column or source field"
    )
    mapper_dict: str = Field("", description="Python mapper_dict draft for etl-framework's SchemaCorrector")
    candidates: Dict[str, List[str]] = Field(
        {}, description="Source field -> up to 3 DPD places Claude considered, best first, for JEV to choose from"
    )
