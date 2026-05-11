from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional

from app.career_path_kg.jd_req_sum.llm_req_sum import get_skill_summary_with_retry

router = APIRouter(prefix="/jd-summarization", tags=["jd-summarization"])


class SkillSummaryRequest(BaseModel):
    skills: List[str]
    # In a real implementation, API key would come from secure configuration
    # For now, we'll note that API key configuration is needed


class SkillSummaryResponse(BaseModel):
    summary: str
    original_count: int
    processed_by: str  # Which API key/index was used


@router.post("/summarize", response_model=SkillSummaryResponse)
async def summarize_skills(request: SkillSummaryRequest):
    """
    Summarize a list of skills into a single representative sentence
    using the Tinix-CareerPathKG job description summarization model
    """
    try:
        # Note: This requires API keys to be configured in the llm_req_sum module
        # Currently the API_KEYS list is empty in the source file
        # In production, these would come from environment variables or secure config

        if not request.skills:
            raise HTTPException(status_code=400, detail="Skills list cannot be empty")

        # For now, return a placeholder since API keys are not configured
        # In a real implementation, we would call:
        # summary = get_skill_summary_with_retry(api_key, request.skills, key_index)

        return SkillSummaryResponse(
            summary="[Placeholder] Skills summarization would occur here with configured API key",
            original_count=len(request.skills),
            processed_by="placeholder"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def jd_summarization_health():
    """Health check for JD summarization service"""
    return {"status": "healthy", "service": "jd-summarization"}
