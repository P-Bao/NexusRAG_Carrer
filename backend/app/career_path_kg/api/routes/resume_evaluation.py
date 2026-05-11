from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from app.career_path_kg.downstream_tasks.resume_evaluation import CVProcessor

router = APIRouter(prefix="/resume-evaluation", tags=["resume-evaluation"])


class ResumeEvaluationRequest(BaseModel):
    cv_skills: List[str]
    job_requirements: List[Dict[str, Any]]
    # Note: model_dir would typically come from configuration
    model_dir: Optional[str] = None


class ResumeEvaluationResponse(BaseModel):
    score_raw: float
    score_display: str
    level: str
    feedback_general: str
    feedback_cluster: str
    strengths: List[str]
    weaknesses: List[str]
    cluster_scores: Dict[str, float]
    # Note: radar_chart_image would be base64 encoded in a real implementation
    radar_chart_image: Optional[str] = None


@router.post("/evaluate", response_model=ResumeEvaluationResponse)
async def evaluate_resume(request: ResumeEvaluationRequest):
    """
    Evaluate a resume against job requirements using the Tinix-CareerPathKG CVProcessor
    """
    try:
        # Note: This requires a trained model to be available
        # The CVProcessor needs a model_dir pointing to a fine-tuned Phobert model
        # For now, we'll return a placeholder indicating the endpoint exists

        if not request.cv_skills:
            raise HTTPException(status_code=400, detail="CV skills list cannot be empty")

        if not request.job_requirements:
            raise HTTPException(status_code=400, detail="Job requirements list cannot be empty")

        # For now, return a placeholder since model is not configured
        # In a real implementation, we would:
        # 1. Initialize CVProcessor with model_dir (from config or env var)
        # 2. Call processor.process(cv_skills, job_requirements)
        # 3. Return the results

        return ResumeEvaluationResponse(
            score_raw=0.0,
            score_display="0%",
            level="Model not configured",
            feedback_general="Resume evaluation endpoint available but model not configured",
            feedback_cluster="",
            strengths=[],
            weaknesses=[],
            cluster_scores={},
            radar_chart_image=None
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def resume_evaluation_health():
    """Health check for resume evaluation service"""
    return {"status": "healthy", "service": "resume-evaluation"}
