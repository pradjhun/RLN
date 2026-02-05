"""AWS Bedrock client wrapper for LLM interactions."""

import json
import logging
import time
from typing import Any, Dict, List, Optional
import boto3
from botocore.exceptions import ClientError, BotoCoreError


# Configure logging
logger = logging.getLogger(__name__)


class BedrockError(Exception):
    """Base exception for Bedrock client errors."""
    pass


class BedrockThrottlingError(BedrockError):
    """Raised when API is throttled."""
    pass


class BedrockTimeoutError(BedrockError):
    """Raised when API request times out."""
    pass


class BedrockValidationError(BedrockError):
    """Raised when request validation fails."""
    pass


class BedrockModelError(BedrockError):
    """Raised when model returns an error."""
    pass


class BedrockClient:
    """
    Wrapper for AWS Bedrock API interactions.
    
    Uses boto3 default credential chain from ~/.aws/credentials.
    Implements retry logic with exponential backoff for API rate limits.
    
    Supports:
    - Claude 3.5 Sonnet model via inference profile
    - Concept extraction from text chunks
    - Question generation from concepts
    
    Error Handling:
    - ThrottlingException: Retries with exponential backoff
    - ModelTimeoutException: Retries with exponential backoff
    - ValidationException: Raises BedrockValidationError
    - Other errors: Raises appropriate BedrockError subclass
    """
    
    # Model ID - Amazon Nova Pro (more capable than Nova Lite)
    # Claude 3.5 Sonnet requires Anthropic EULA acceptance in AWS Console
    # MODEL_ID = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    MODEL_ID = "amazon.nova-pro-v1:0"
    
    # Retry configuration
    MAX_RETRIES = 3
    INITIAL_RETRY_DELAY = 1.0  # seconds
    MAX_RETRY_DELAY = 10.0  # seconds
    
    # Prompt template for concept extraction
    CONCEPT_EXTRACTION_SYSTEM_PROMPT = """You are an expert educational content analyzer. Your task is to extract key concepts from educational text content.

For each concept you identify, you must:
1. Provide the concept text (the term, definition, relationship, or process)
2. Assign a relevance score from 0.0 to 1.0 (1.0 being most relevant to the content)
3. Classify the concept type as one of: "term", "definition", "relationship", or "process"
4. Provide brief context explaining why this concept is important

Concept Types:
- "term": A key vocabulary word or technical term
- "definition": A formal definition or explanation of a concept
- "relationship": A connection or relationship between concepts
- "process": A procedure, sequence of steps, or mechanism

You MUST respond with valid JSON only. No additional text or explanation outside the JSON."""

    CONCEPT_EXTRACTION_USER_TEMPLATE = """Extract key concepts from the following educational text. Return a JSON object with a "concepts" array.

TEXT:
{text}

Return your response in this exact JSON format:
{{
    "concepts": [
        {{
            "text": "The concept text or term",
            "relevance_score": 0.85,
            "concept_type": "term",
            "context": "Brief explanation of why this concept is important"
        }},
        {{
            "text": "Photosynthesis converts light energy to chemical energy",
            "relevance_score": 0.95,
            "concept_type": "process",
            "context": "Core process that enables plants to produce food"
        }}
    ]
}}

Extract between 3-10 concepts depending on the content length and complexity. Focus on the most important and educationally relevant concepts."""
    
    def __init__(self, region_name: str = "us-east-1"):
        """
        Initialize Bedrock client.
        
        Args:
            region_name: AWS region name (default: us-east-1)
        """
        self.region_name = region_name
        self._client = None
    
    @property
    def client(self):
        """Lazy initialization of boto3 client."""
        if self._client is None:
            self._client = boto3.client(
                service_name="bedrock-runtime",
                region_name=self.region_name
            )
        return self._client
    
    def invoke_model(
        self,
        messages: List[Dict[str, Any]],
        system: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.5,
        top_p: float = 0.9,
    ) -> Dict[str, Any]:
        """
        Invoke LLM model with retry logic.
        
        Supports both Claude (Anthropic) and Nova (Amazon) models.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            system: Optional system prompt
            max_tokens: Maximum tokens to generate (default: 4096)
            temperature: Sampling temperature 0.0-1.0 (default: 0.5)
            top_p: Nucleus sampling parameter (default: 0.9)
        
        Returns:
            Response dict from Bedrock API (normalized format)
        
        Raises:
            BedrockThrottlingError: If API is throttled after all retries
            BedrockTimeoutError: If API times out after all retries
            BedrockValidationError: If request validation fails
            BedrockModelError: If model returns an error
            BedrockError: For other API errors
        """
        # Build request body based on model type
        if "anthropic" in self.MODEL_ID:
            # Claude/Anthropic format
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
            }
            if system:
                request_body["system"] = system
        else:
            # Amazon Nova format
            request_body = {
                "messages": messages,
                "inferenceConfig": {
                    "maxTokens": max_tokens,
                    "temperature": temperature,
                    "topP": top_p,
                }
            }
            if system:
                request_body["system"] = [{"text": system}]
        
        # Retry loop with exponential backoff
        retry_delay = self.INITIAL_RETRY_DELAY
        last_error = None
        
        for attempt in range(self.MAX_RETRIES):
            try:
                logger.debug(
                    f"Invoking Bedrock model (attempt {attempt + 1}/{self.MAX_RETRIES})"
                )
                
                response = self.client.invoke_model(
                    modelId=self.MODEL_ID,
                    body=json.dumps(request_body),
                    contentType="application/json",
                    accept="application/json"
                )
                
                # Parse response
                response_body = json.loads(response["body"].read())
                logger.debug("Bedrock model invocation successful")
                return response_body
                
            except ClientError as e:
                error_code = e.response.get("Error", {}).get("Code", "")
                error_message = e.response.get("Error", {}).get("Message", str(e))
                last_error = e
                
                logger.warning(
                    f"Bedrock API error (attempt {attempt + 1}): {error_code} - {error_message}"
                )
                
                # Handle throttling - retry with backoff
                if error_code == "ThrottlingException":
                    if attempt < self.MAX_RETRIES - 1:
                        logger.info(f"Throttled, retrying in {retry_delay:.1f}s...")
                        time.sleep(retry_delay)
                        retry_delay = min(retry_delay * 2, self.MAX_RETRY_DELAY)
                        continue
                    raise BedrockThrottlingError(
                        f"API throttled after {self.MAX_RETRIES} retries: {error_message}"
                    ) from e
                
                # Handle timeout - retry with backoff
                if error_code == "ModelTimeoutException":
                    if attempt < self.MAX_RETRIES - 1:
                        logger.info(f"Timeout, retrying in {retry_delay:.1f}s...")
                        time.sleep(retry_delay)
                        retry_delay = min(retry_delay * 2, self.MAX_RETRY_DELAY)
                        continue
                    raise BedrockTimeoutError(
                        f"Model timeout after {self.MAX_RETRIES} retries: {error_message}"
                    ) from e
                
                # Handle validation errors - don't retry
                if error_code == "ValidationException":
                    logger.error(f"Validation error: {error_message}")
                    raise BedrockValidationError(
                        f"Request validation failed: {error_message}"
                    ) from e
                
                # Handle model errors - don't retry
                if error_code == "ModelErrorException":
                    logger.error(f"Model error: {error_message}")
                    raise BedrockModelError(
                        f"Model returned an error: {error_message}"
                    ) from e
                
                # Handle access denied - don't retry
                if error_code in ["AccessDeniedException", "UnauthorizedException"]:
                    logger.error(f"Access denied: {error_message}")
                    raise BedrockError(
                        f"Access denied to Bedrock API: {error_message}"
                    ) from e
                
                # Other errors - don't retry
                logger.error(f"Unexpected error: {error_code} - {error_message}")
                raise BedrockError(
                    f"Bedrock API error: {error_code} - {error_message}"
                ) from e
                
            except BotoCoreError as e:
                logger.error(f"BotoCore error: {str(e)}")
                raise BedrockError(f"AWS SDK error: {str(e)}") from e
            
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse response: {str(e)}")
                raise BedrockError(f"Failed to parse API response: {str(e)}") from e
        
        # All retries exhausted (shouldn't reach here normally)
        if last_error:
            raise BedrockError(f"All retries exhausted: {str(last_error)}") from last_error
        raise BedrockError("All retries exhausted")
    
    def extract_text_from_response(self, response: Dict[str, Any]) -> str:
        """
        Extract text content from Bedrock API response.
        
        Supports both Claude (Anthropic) and Nova (Amazon) response formats.
        
        Args:
            response: Response dict from invoke_model
        
        Returns:
            Extracted text content
        """
        # Try Nova format first (output.message.content)
        if "output" in response:
            output = response.get("output", {})
            message = output.get("message", {})
            content = message.get("content", [])
            if content:
                text_parts = []
                for block in content:
                    if isinstance(block, dict) and "text" in block:
                        text_parts.append(block.get("text", ""))
                return "".join(text_parts)
        
        # Claude format (content array at top level)
        content = response.get("content", [])
        if not content:
            return ""
        
        # Claude returns content as list of content blocks
        text_parts = []
        for block in content:
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
        
        return "".join(text_parts)
    
    def create_message(self, role: str, content: str) -> Dict[str, Any]:
        """
        Create a message dict for the Messages API.
        
        Supports both Claude and Nova message formats.
        
        Args:
            role: Message role ('user' or 'assistant')
            content: Message content
        
        Returns:
            Message dict
        """
        if "anthropic" in self.MODEL_ID:
            # Claude format - content as string
            return {
                "role": role,
                "content": content
            }
        else:
            # Nova format - content as array of content blocks
            return {
                "role": role,
                "content": [{"text": content}]
            }
    
    def invoke_with_text(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.5,
    ) -> str:
        """
        Convenience method to invoke model with a simple text prompt.
        
        Args:
            prompt: User prompt text
            system: Optional system prompt
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
        
        Returns:
            Generated text response
        """
        messages = [self.create_message("user", prompt)]
        response = self.invoke_model(
            messages=messages,
            system=system,
            max_tokens=max_tokens,
            temperature=temperature
        )
        return self.extract_text_from_response(response)



    def extract_concepts(
        self,
        text: str,
        chunk_id: str,
        max_tokens: int = 4096,
        temperature: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """
        Extract concepts from text using Claude 3.5 Sonnet.
        
        This method uses the concept extraction prompt template to analyze
        educational text and extract key concepts with relevance scores.
        
        Args:
            text: The text content to analyze
            chunk_id: ID of the source chunk (for tracking)
            max_tokens: Maximum tokens to generate (default: 4096)
            temperature: Sampling temperature (default: 0.5)
        
        Returns:
            List of concept dictionaries with keys:
            - text: The concept text
            - relevance_score: Float between 0.0 and 1.0
            - concept_type: One of "term", "definition", "relationship", "process"
            - context: Brief explanation of the concept's importance
            - source_chunk_id: The chunk ID this concept was extracted from
        
        Raises:
            BedrockError: If API call fails
            ValueError: If response cannot be parsed as valid concepts
        """
        # Format the user prompt with the text
        user_prompt = self.CONCEPT_EXTRACTION_USER_TEMPLATE.format(text=text)
        
        logger.debug(f"Extracting concepts from chunk {chunk_id}")
        
        # Call the model
        response_text = self.invoke_with_text(
            prompt=user_prompt,
            system=self.CONCEPT_EXTRACTION_SYSTEM_PROMPT,
            max_tokens=max_tokens,
            temperature=temperature
        )
        
        # Parse the JSON response
        concepts = self._parse_concept_response(response_text, chunk_id)
        
        logger.info(f"Extracted {len(concepts)} concepts from chunk {chunk_id}")
        return concepts
    
    def _parse_concept_response(
        self,
        response_text: str,
        chunk_id: str
    ) -> List[Dict[str, Any]]:
        """
        Parse the concept extraction response from Claude.
        
        Args:
            response_text: Raw text response from the model
            chunk_id: Source chunk ID to add to each concept
        
        Returns:
            List of validated concept dictionaries
        
        Raises:
            ValueError: If response cannot be parsed or validated
        """
        # Try to extract JSON from the response
        try:
            # Handle case where response might have markdown code blocks
            json_text = response_text.strip()
            if json_text.startswith("```"):
                # Remove markdown code block markers
                lines = json_text.split("\n")
                json_lines = []
                in_block = False
                for line in lines:
                    if line.startswith("```"):
                        in_block = not in_block
                        continue
                    if in_block or not line.startswith("```"):
                        json_lines.append(line)
                json_text = "\n".join(json_lines)
            
            data = json.loads(json_text)
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse concept response as JSON: {e}")
            logger.debug(f"Response text: {response_text[:500]}...")
            raise ValueError(f"Invalid JSON response from model: {e}") from e
        
        # Extract concepts array
        if isinstance(data, dict) and "concepts" in data:
            raw_concepts = data["concepts"]
        elif isinstance(data, list):
            raw_concepts = data
        else:
            raise ValueError(
                f"Expected 'concepts' array in response, got: {type(data)}"
            )
        
        # Validate and normalize each concept
        validated_concepts = []
        valid_types = {"term", "definition", "relationship", "process"}
        
        for i, concept in enumerate(raw_concepts):
            try:
                # Validate required fields
                if not isinstance(concept, dict):
                    logger.warning(f"Concept {i} is not a dict, skipping")
                    continue
                
                text = concept.get("text", "").strip()
                if not text:
                    logger.warning(f"Concept {i} has empty text, skipping")
                    continue
                
                # Parse and validate relevance score
                relevance_score = concept.get("relevance_score", 0.5)
                try:
                    relevance_score = float(relevance_score)
                except (TypeError, ValueError):
                    relevance_score = 0.5
                
                # Clamp to valid range
                relevance_score = max(0.0, min(1.0, relevance_score))
                
                # Validate concept type
                concept_type = concept.get("concept_type", "term").lower()
                if concept_type not in valid_types:
                    concept_type = "term"
                
                # Get context
                context = concept.get("context", "").strip()
                if not context:
                    context = f"Concept extracted from educational content"
                
                validated_concepts.append({
                    "text": text,
                    "relevance_score": relevance_score,
                    "concept_type": concept_type,
                    "context": context,
                    "source_chunk_id": chunk_id
                })
                
            except Exception as e:
                logger.warning(f"Failed to validate concept {i}: {e}")
                continue
        
        if not validated_concepts:
            raise ValueError("No valid concepts extracted from response")
        
        return validated_concepts
    
    def get_concept_extraction_prompt(self, text: str) -> tuple:
        """
        Get the system and user prompts for concept extraction.
        
        This is useful for testing or when you need to customize the prompts.
        
        Args:
            text: The text to include in the user prompt
        
        Returns:
            Tuple of (system_prompt, user_prompt)
        """
        return (
            self.CONCEPT_EXTRACTION_SYSTEM_PROMPT,
            self.CONCEPT_EXTRACTION_USER_TEMPLATE.format(text=text)
        )
    
    # Chapter detection prompts
    CHAPTER_DETECTION_SYSTEM_PROMPT = """You are an expert document structure analyzer. Your task is to identify ALL chapters, modules, units, sections, or major divisions in educational documents.

You must identify ALL major structural divisions, regardless of their formatting. Look for patterns like:
- Chapter 1, Chapter 2, etc.
- Module 1, Module 2, Module-1, MODULE I, Module - 1, etc.
- Unit 1, Unit 2, etc.
- Part 1, Part I, Part One, etc.
- Section 1, Section 2, etc.
- Lesson 1, Lesson 2, etc.
- Topic 1, Topic 2, etc.
- Any numbered or named major divisions

IMPORTANT:
- Be VERY thorough - scan the ENTIRE text provided
- Do NOT miss any chapters/modules even if they appear later in the document
- Look for Table of Contents which often lists all chapters
- Some documents have ads, prefaces, or introductions before the actual chapters start
- Chapters may have inconsistent formatting (e.g., "Module 1" vs "MODULE-2" vs "Module - 3")

You MUST respond with valid JSON only. No additional text or explanation outside the JSON."""

    CHAPTER_DETECTION_USER_TEMPLATE = """Analyze this document text and identify ALL chapters, modules, units, or major sections.

The text below contains samples from DIFFERENT PARTS of the document (beginning, middle, and end) to help you find all chapters.

For each chapter/module found, provide:
1. The exact title as it appears in the document
2. A short snippet of text that appears right after the title (first 50 characters)

DOCUMENT TEXT:
{text}

Return your response in this exact JSON format:
{{
    "chapters": [
        {{
            "number": 1,
            "title": "Module 1: Introduction to Programming",
            "title_snippet": "This module covers the basics..."
        }},
        {{
            "number": 2,
            "title": "Module 2: Data Types and Variables",
            "title_snippet": "In this module, we will explore..."
        }}
    ],
    "total_chapters_found": 2,
    "chapter_type": "module"
}}

Important:
- List ALL chapters/modules in order (even if you only see some in the text samples)
- Use the exact title text from the document
- The "chapter_type" should be: "chapter", "module", "unit", "part", "section", "lesson", or "topic"
- If you see chapters 1, 3, 5, 7 in the samples, infer that 2, 4, 6 likely exist too
- If no clear chapter structure is found, return an empty chapters array"""

    def detect_chapters(
        self,
        content: str,
        max_content_length: int = 100000,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """
        Use LLM to detect chapters/modules in document content.
        
        This method analyzes the document structure using AI to identify
        all chapters, modules, units, or sections regardless of formatting.
        
        Uses smart sampling to capture content from beginning, middle, and end
        of the document to ensure all chapters are found even in large documents
        with lots of front matter (ads, preface, etc.).
        
        Args:
            content: The full document text content
            max_content_length: Maximum characters to send to LLM (default: 100000)
            max_tokens: Maximum tokens to generate (default: 4096)
            temperature: Sampling temperature (default: 0.3 for consistency)
        
        Returns:
            List of chapter dictionaries with keys:
            - number: Chapter number (int)
            - title: Full chapter title (str)
            - title_snippet: Text snippet after title (str)
        
        Raises:
            BedrockError: If API call fails
            ValueError: If response cannot be parsed
        """
        # Use smart sampling to capture content from different parts of the document
        text_to_analyze = self._sample_content_for_chapter_detection(content, max_content_length)
        
        # Format the user prompt
        user_prompt = self.CHAPTER_DETECTION_USER_TEMPLATE.format(text=text_to_analyze)
        
        logger.info(f"Detecting chapters using LLM (analyzing {len(text_to_analyze)} chars from {len(content)} total)...")
        
        # Call the model with low temperature for consistency
        response_text = self.invoke_with_text(
            prompt=user_prompt,
            system=self.CHAPTER_DETECTION_SYSTEM_PROMPT,
            max_tokens=max_tokens,
            temperature=temperature
        )
        
        # Parse the JSON response
        chapters = self._parse_chapter_response(response_text)
        
        logger.info(f"LLM detected {len(chapters)} chapters")
        return chapters
    
    def _sample_content_for_chapter_detection(
        self,
        content: str,
        max_length: int = 100000
    ) -> str:
        """
        Smart sampling of document content for chapter detection.
        
        Takes samples from beginning, middle sections, and end of the document
        to ensure all chapters are captured even in large documents with
        lots of front matter (ads, preface, table of contents, etc.).
        
        Args:
            content: Full document content
            max_length: Maximum total characters to return
        
        Returns:
            Sampled content string with markers
        """
        content_len = len(content)
        
        # If content is small enough, return it all
        if content_len <= max_length:
            return content
        
        # Calculate sample sizes
        # Give more weight to beginning (often has TOC) and distribute rest
        num_samples = 5  # beginning, 3 middle sections, end
        sample_size = max_length // num_samples
        
        samples = []
        
        # Sample 1: Beginning (often has Table of Contents)
        samples.append(("=== BEGINNING OF DOCUMENT ===", content[:sample_size]))
        
        # Sample 2-4: Three evenly spaced middle sections
        # This helps catch chapters that appear throughout the document
        middle_positions = [
            content_len // 4,      # 25%
            content_len // 2,      # 50%
            3 * content_len // 4,  # 75%
        ]
        
        for i, pos in enumerate(middle_positions, 2):
            start = max(0, pos - sample_size // 2)
            end = min(content_len, start + sample_size)
            samples.append((f"=== MIDDLE SECTION {i-1} (around {pos * 100 // content_len}%) ===", 
                          content[start:end]))
        
        # Sample 5: End of document
        samples.append(("=== END OF DOCUMENT ===", content[-sample_size:]))
        
        # Combine samples with markers
        result_parts = []
        for marker, sample_text in samples:
            result_parts.append(f"\n{marker}\n{sample_text}")
        
        return "\n".join(result_parts)
    
    def _parse_chapter_response(self, response_text: str) -> List[Dict[str, Any]]:
        """
        Parse the chapter detection response from LLM.
        
        Args:
            response_text: Raw text response from the model
        
        Returns:
            List of validated chapter dictionaries
        
        Raises:
            ValueError: If response cannot be parsed or validated
        """
        try:
            # Handle markdown code blocks
            json_text = response_text.strip()
            if json_text.startswith("```"):
                lines = json_text.split("\n")
                json_lines = []
                in_block = False
                for line in lines:
                    if line.startswith("```"):
                        in_block = not in_block
                        continue
                    if in_block or not line.startswith("```"):
                        json_lines.append(line)
                json_text = "\n".join(json_lines)
            
            data = json.loads(json_text)
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse chapter response as JSON: {e}")
            logger.debug(f"Response text: {response_text[:500]}...")
            raise ValueError(f"Invalid JSON response from model: {e}") from e
        
        # Extract chapters array
        if isinstance(data, dict) and "chapters" in data:
            raw_chapters = data["chapters"]
        elif isinstance(data, list):
            raw_chapters = data
        else:
            raise ValueError(f"Expected 'chapters' array in response, got: {type(data)}")
        
        # Validate each chapter
        validated_chapters = []
        for i, chapter in enumerate(raw_chapters):
            try:
                if not isinstance(chapter, dict):
                    continue
                
                title = chapter.get("title", "").strip()
                if not title:
                    continue
                
                number = chapter.get("number", i + 1)
                try:
                    number = int(number)
                except (TypeError, ValueError):
                    number = i + 1
                
                snippet = chapter.get("title_snippet", "").strip()
                
                validated_chapters.append({
                    "number": number,
                    "title": title,
                    "title_snippet": snippet
                })
                
            except Exception as e:
                logger.warning(f"Failed to validate chapter {i}: {e}")
                continue
        
        return validated_chapters
