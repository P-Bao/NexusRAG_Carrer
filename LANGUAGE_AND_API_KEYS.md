# Language Support and Multiple API Keys Configuration

## Multiple API Keys Support

The integrated Tinix-CareerPathKG job description summarization module already supports multiple API keys with automatic retry and rotation logic. This is implemented in:

`/mnt/d/code/mock-interview/Tinix-CareerPathKG/src/jd_req_sum/llm_req_sum.py`

### How it Works:
1. The module contains an `API_KEYS` list that can hold multiple API keys
2. The `get_skill_summary_with_retry()` function iterates through keys with retry logic
3. When a key encounters rate limiting (429) or expiration, it moves to the next key
4. Exhausted keys are tracked to avoid repeated failures

### Configuration:
To use multiple API keys, you need to:

1. **Update the Tinix-CareerPathKG source** (or create a wrapper):
   ```python
   # In llm_req_sum.py, replace the empty API_KEYS list:
   API_KEYS = [
       "your-first-api-key-here",
       "your-second-api-key-here", 
       "your-third-api-key-here"
   ]
   ```

2. **Or configure via environment variables** (recommended approach):
   Modify the career_path_kg API endpoints to read API keys from environment:
   ```python
   # In your API endpoint, instead of using hardcoded keys:
   import os
   api_keys_str = os.getenv("TINIX_CAREER_PATH_API_KEYS", "")
   API_KEYS = [key.strip() for key in api_keys_str.split(",") if key.strip()]
   ```

3. **Update .env.example** to include:
   ```
   # Tinix-CareerPathKG API Keys (comma-separated for multiple keys)
   TINIX_CAREER_PATH_API_KEYS=your-key-1,your-key-2,your-key-3
   ```

### Current Placeholder Implementation:
In my current implementation, the JD summarization endpoint returns a placeholder message noting that API keys are not configured. To enable real functionality, you would need to implement one of the above approaches.

## Language Support (English/Vietnamese)

The system currently supports both languages with different approaches:

### 1. **Processing Language Agnosticism**
The core Tinix-CareerPathKG algorithms (skill matching, career guidance, resume evaluation) are largely language-agnostic because they:
- Work with skill vectors and embeddings
- Use semantic similarity rather than literal text matching
- Depend on the underlying multilingual capabilities of models like PhoBERT and Gemini

### 2. **Current Language State**
- **Tinix-CareerPathKG source code**: Contains Vietnamese comments and some Vietnamese print/log statements
- **NexusRAG core**: English-language API responses and UI
- **Embedding models**: `BAAI/bge-m3` and `gemini-embedding-001` support multiple languages including Vietnamese
- **LLM models**: `gemini-2.5-flash` supports Vietnamese

### 3. **Implementation Approaches for Bilingual Support**

#### Option A: Language Parameter in API Endpoints
Add a `language` parameter to all integrated API endpoints:
```python
# Example for career guidance endpoint
@router.post("/guidance")
async def get_career_guidance(request: CareerGuidanceRequest, language: str = "en"):
    # Process request
    # If language == "vi": translate/input Vietnamese, output Vietnamese
    # Else: use English (default)
```

#### Option B: Accept-Language Header Detection
Use standard HTTP `Accept-Language` header:
```python
from fastapi import Request

@router.post("/guidance")
async def get_career_guidance(request: Request, payload: CareerGuidanceRequest):
    language = request.headers.get("accept-language", "en").split(',')[0].split('-')[0]
    # Process based on language ('vi' or 'en')
```

#### Option C: Workspace/Language Setting
Store language preference per user/workspace in the database and retrieve it during requests.

### 4. **Recommended Implementation**

For the integrated modules, I recommend:

1. **Update .env.example** to include language configuration:
   ```
   # Default language for API responses (en, vi, etc.)
   DEFAULT_API_LANGUAGE=en
   # Supported languages
   SUPPORTED_LANGUAGES=en,vi
   ```

2. **Create a language utility service**:
   ```python
   # backend/app/services/language_service.py
   from typing import Dict, Any
   from app.core.config import get_settings

   class LanguageService:
       def __init__(self):
           self.settings = get_settings()
           self.default_language = self.settings.DEFAULT_API_LANGUAGE
           self.supported = set(self.settings.SUPPORTED_LANGUAGES.split(','))
       
       def get_language(self, requested: str = None) -> str:
           if requested and requested in self.supported:
               return requested
           return self.default_language
       
       def localize_response(self, data: Dict[Any, Any], language: str) -> Dict[Any, Any]:
           # Add localization logic here
           # For now, pass through - actual translation would happen at service level
           return data
   ```

3. **Update API endpoints** to use language service:
   ```python
   from app.services.language_service import LanguageService
   lang_service = LanguageService()
   
   @router.post("/guidance")
   async def get_career_guidance(request: CareerGuidanceRequest, 
                                language: str = None):
       lang = lang_service.get_language(language)
       # Process with language awareness
       result = await process_career_guidance(request, lang)
       return lang_service.localize_response(result, lang)
   ```

### 5. **Handling Vietnamese Content in Tinix-CareerPathKG**
The Tinix-CareerPathKG module contains Vietnamese hardcoded strings (like print statements and comments). For production use:

- **Comments**: Can remain Vietnamese (they don't affect execution)
- **Print/log statements**: Consider making these language-aware or switching to English for consistency
- **User-facing text**: Any text returned by the modules should be localized based on language selection

### 6. **Model Language Capabilities**
- **PhoBERT** (used in resume_evaluation.py): Primarily Vietnamese
- **Gemini models**: Strong multilingual support including Vietnamese
- **BGE-M3 embedding model**: Designed for multilingual use
- **Skill matching logic**: Language agnostic when using multilingual embeddings

## Practical Recommendations

### For Immediate Use:
1. To enable multiple API keys: Update the `API_KEYS` list in `Tinix-CareerPathKG/src/jd_req_sum/llm_req_sum.py` with your actual keys
2. For language: The system will work with Vietnamese input/output naturally due to the multilingual models, but API responses/documentation will be in English

### For Full Bilingual Support:
1. Implement the language service approach described above
2. Update API endpoints to accept and use language parameters
3. Consider externalizing user-facing strings from Tinix-CareerPathKG modules
4. Test with Vietnamese inputs to verify end-to-end Vietnamese support

### Environment Variable Example:
```env
# .env file
TINIX_CAREER_PATH_API_KEYS=key1,key2,key3
DEFAULT_API_LANGUAGE=vi
SUPPORTED_LANGUAGES=en,vi
```

This configuration would allow:
- Automatic rotation across 3 API keys for summarization requests
- Vietnamese as the default response language
- Support for both English and Vietnamese based on request parameters