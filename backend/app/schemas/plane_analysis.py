from datetime import datetime
from math import isfinite

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.case import ApiModel


class PlaneAnalysisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    distance_threshold: float = Field(default=0.02, alias="distanceThreshold", gt=0, le=10, strict=True)
    num_iterations: int = Field(default=1000, alias="numIterations", ge=100, le=10000, strict=True)
    min_inliers: int = Field(default=100, alias="minInliers", ge=3, le=250000, strict=True)
    max_planes: int = Field(default=5, alias="maxPlanes", ge=1, le=20, strict=True)
    voxel_size: float = Field(default=0.05, alias="voxelSize", gt=0, le=10, strict=True)

    @field_validator("distance_threshold", "voxel_size")
    @classmethod
    def finite(cls, value: float) -> float:
        if not isfinite(value):
            raise ValueError("must be a finite number")
        return value


class PlaneAnalysisData(ApiModel):
    id: str
    case_version_id: str = Field(serialization_alias="caseVersionId")
    status: str
    parameters: dict
    algorithm_version: str = Field(serialization_alias="algorithmVersion")
    coordinate_unit: str = Field(serialization_alias="coordinateUnit")
    input_point_count: int | None = Field(serialization_alias="inputPointCount")
    analysis_point_count: int | None = Field(serialization_alias="analysisPointCount")
    result_count: int = Field(serialization_alias="resultCount")
    error_message: str | None = Field(serialization_alias="errorMessage")
    created_at: datetime = Field(serialization_alias="createdAt")
    started_at: datetime | None = Field(serialization_alias="startedAt")
    finished_at: datetime | None = Field(serialization_alias="finishedAt")


class PlaneResultData(ApiModel):
    id: str
    sequence: int
    equation: dict
    inlier_count: int = Field(serialization_alias="inlierCount")
    inlier_ratio: float = Field(serialization_alias="inlierRatio")
    boundary_polygon: list[dict] = Field(serialization_alias="boundaryPolygon")
    bounds: dict


class PlaneAnalysisResultsData(ApiModel):
    analysis_id: str = Field(serialization_alias="analysisId")
    status: str
    coordinate_unit: str = Field(serialization_alias="coordinateUnit")
    inlier_ratio_denominator: str = Field(serialization_alias="inlierRatioDenominator")
    error_message: str | None = Field(serialization_alias="errorMessage")
    planes: list[PlaneResultData]
