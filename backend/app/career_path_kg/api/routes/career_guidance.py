from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

from app.career_path_kg.downstream_tasks.career_guidance import career_guidance_pipeline, encode_node, decode_node
from app.career_path_kg.downstream_tasks.skill_based_matching import compute_job_score
from app.career_path_kg.downstream_tasks.resume_evaluation import CVProcessor

router = APIRouter(prefix="/career-guidance", tags=["career-guidance"])


class CareerGuidanceRequest(BaseModel):
    current_role: str
    current_level: str
    target_role: str
    target_level: str
    skills: List[str]


class SkillGapAnalysisRequest(BaseModel):
    current_skills: List[str]
    target_skills: List[str]


class JobMatchRequest(BaseModel):
    cv_skills: List[str]
    job_requirements: List[Dict[str, Any]]


@router.post("/guidance")
async def get_career_guidance(request: CareerGuidanceRequest):
    """
    Get career guidance from current role/level to target role/level
    """
    try:
        result = career_guidance_pipeline(
            current_role=request.current_role,
            current_level=request.current_level,
            target_role=request.target_role,
            target_level=request.target_level,
            skills=request.skills
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/skill-gap")
async def analyze_skill_gap(request: SkillGapAnalysisRequest):
    """
    Analyze skill gap between current and target skills
    """
    try:
        from app.career_path_kg.downstream_tasks.career_guidance import compute_skill_gap
        gap = compute_skill_gap(request.current_skills, request.target_skills)
        return {"skill_gap": gap}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/job-match")
async def compute_job_match(request: JobMatchRequest):
    """
    Compute match between CV skills and job requirements
    """
    try:
        # This would require initializing a CVProcessor, which needs a model
        # For now, we'll return a placeholder that indicates the endpoint exists
        return {
            "message": "Job matching endpoint available",
            "cv_skills_count": len(request.cv_skills),
            "job_requirements_count": len(request.job_requirements)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def career_guidance_health():
    """Health check for career guidance service"""
    return {"status": "healthy", "service": "career-guidance"}
