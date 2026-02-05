"""Question Generator component for generating questions from concepts.

This module contains prompt templates for question generation using AWS Bedrock
with Claude 3.5 Sonnet. The prompts are designed to generate questions in JSON
format for consistent parsing.

Question Types:
- MULTIPLE_CHOICE: Questions with 4 options (A, B, C, D)
- SHORT_ANSWER: Questions requiring brief text answers
- ESSAY: Questions requiring longer explanations

Difficulty Levels:
- EASY: Basic recall and understanding
- MEDIUM: Application and analysis
- HARD: Synthesis and evaluation

Requirements: 7.1, 7.2, 7.3, 7.4
"""

import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional

from src.models.enums import QuestionType, DifficultyLevel, ConceptType
from src.models.concept import Concept
from src.models.question import Question


# Configure logging
logger = logging.getLogger(__name__)


class QuestionGeneratorPrompts:
    """
    Prompt templates for question generation using Claude 3.5 Sonnet.
    
    This class contains all prompt templates as class constants for:
    - System prompts explaining the role of the educational question generator
    - User prompt templates with placeholders for concept, type, and difficulty
    - JSON output format specifications
    - Few-shot examples for each question type and difficulty level
    
    The prompts are designed to produce structured JSON output for consistent parsing.
    """
    
    # =========================================================================
    # SYSTEM PROMPTS
    # =========================================================================
    
    SYSTEM_PROMPT = """You are an expert educational question generator. Your task is to create high-quality assessment questions from educational concepts.

Your responsibilities:
1. Generate questions that accurately test understanding of the given concept
2. Match the specified difficulty level precisely
3. Create questions appropriate for the specified question type
4. Provide clear, unambiguous question text
5. Include accurate answers and explanations

Difficulty Level Guidelines:
- EASY: Test basic recall and recognition. Questions should ask for definitions, facts, or simple identification.
- MEDIUM: Test application and analysis. Questions should require explaining concepts, comparing ideas, or applying knowledge to scenarios.
- HARD: Test synthesis and evaluation. Questions should require analyzing complex relationships, critiquing ideas, or creating new connections.

Question Type Guidelines:
- MULTIPLE_CHOICE: Create one correct answer and three plausible distractors. Distractors should be related to the topic but clearly incorrect.
- SHORT_ANSWER: Create questions that can be answered in 1-3 sentences. The answer should be specific and verifiable.
- ESSAY: Create open-ended questions that require extended responses. Include key points that should be covered in the answer.

You MUST respond with valid JSON only. No additional text or explanation outside the JSON structure."""

    # =========================================================================
    # MULTIPLE CHOICE QUESTION PROMPTS
    # =========================================================================
    
    MCQ_USER_TEMPLATE = """Generate a {difficulty} multiple choice question about the following concept.

CONCEPT: {concept_text}
CONCEPT TYPE: {concept_type}
CONTEXT: {context}

Requirements:
1. Create a clear, unambiguous question
2. Provide exactly 4 options labeled A, B, C, D
3. Ensure only one option is correct
4. Make distractors plausible but clearly incorrect
5. Match the {difficulty} difficulty level
6. Provide a DETAILED explanation (3-5 sentences) that explains why the correct answer is right AND why each distractor is wrong

Return your response in this exact JSON format:
{{
    "question_text": "The question text here",
    "options": {{
        "A": "First option",
        "B": "Second option",
        "C": "Third option",
        "D": "Fourth option"
    }},
    "correct_answer": "A",
    "explanation": "Detailed explanation (3-5 sentences) of why the correct answer is right. Also explain why each of the other options (distractors) is incorrect, addressing common misconceptions."
}}

{examples}"""

    MCQ_EASY_EXAMPLE = """Example for EASY difficulty:
Concept: "Photosynthesis is the process by which plants convert light energy into chemical energy"
{{
    "question_text": "What is photosynthesis?",
    "options": {{
        "A": "The process by which plants convert light energy into chemical energy",
        "B": "The process by which animals digest food",
        "C": "The process by which water evaporates from leaves",
        "D": "The process by which plants absorb minerals from soil"
    }},
    "correct_answer": "A",
    "explanation": "Photosynthesis is defined as the process of converting light energy to chemical energy. The other options describe different biological processes."
}}"""

    MCQ_MEDIUM_EXAMPLE = """Example for MEDIUM difficulty:
Concept: "Photosynthesis occurs in chloroplasts and requires light, water, and carbon dioxide"
{{
    "question_text": "A plant is placed in a sealed container with no light source. What will happen to the rate of photosynthesis?",
    "options": {{
        "A": "It will increase because the plant can use stored energy",
        "B": "It will decrease and eventually stop due to lack of light",
        "C": "It will remain constant because water is still available",
        "D": "It will fluctuate depending on the temperature"
    }},
    "correct_answer": "B",
    "explanation": "Light is essential for photosynthesis. Without light, the light-dependent reactions cannot occur, so photosynthesis will stop. The other options incorrectly suggest photosynthesis can continue without light."
}}"""

    MCQ_HARD_EXAMPLE = """Example for HARD difficulty:
Concept: "The Calvin cycle uses ATP and NADPH from light reactions to fix carbon dioxide into glucose"
{{
    "question_text": "If a plant's chloroplasts were modified to produce twice the normal amount of ATP but the same amount of NADPH, how would this affect the Calvin cycle?",
    "options": {{
        "A": "Glucose production would double because ATP is the limiting factor",
        "B": "The cycle would be unaffected because NADPH is the primary energy carrier",
        "C": "The cycle would be limited by NADPH availability, preventing proportional increase in glucose",
        "D": "The excess ATP would be converted to NADPH to balance the cycle"
    }},
    "correct_answer": "C",
    "explanation": "The Calvin cycle requires both ATP and NADPH in specific ratios. Even with excess ATP, the cycle cannot proceed faster than NADPH allows. ATP cannot be directly converted to NADPH, and both are required for carbon fixation."
}}"""

    # =========================================================================
    # SHORT ANSWER QUESTION PROMPTS
    # =========================================================================
    
    SHORT_ANSWER_USER_TEMPLATE = """Generate a {difficulty} short answer question about the following concept.

CONCEPT: {concept_text}
CONCEPT TYPE: {concept_type}
CONTEXT: {context}

Requirements:
1. Create a question that requires a detailed explanation
2. The answer should be comprehensive (3-5 sentences minimum)
3. Match the {difficulty} difficulty level
4. Avoid yes/no questions
5. Include a thorough explanation with examples where appropriate

Return your response in this exact JSON format:
{{
    "question_text": "The question text here",
    "answer": "A comprehensive, detailed answer (3-5 sentences minimum) that fully explains the concept with examples and context",
    "key_points": ["Point 1 that should be mentioned", "Point 2 that should be mentioned", "Point 3 that should be mentioned"],
    "explanation": "Additional context about what makes a good answer"
}}

{examples}"""

    SHORT_ANSWER_EASY_EXAMPLE = """Example for EASY difficulty:
Concept: "Mitochondria are the powerhouses of the cell, producing ATP through cellular respiration"
{{
    "question_text": "What is the primary function of mitochondria in a cell?",
    "answer": "Mitochondria are often called the 'powerhouses of the cell' because their primary function is to produce ATP (adenosine triphosphate) through a process called cellular respiration. ATP is the main energy currency used by cells to perform various functions such as muscle contraction, nerve impulse transmission, and protein synthesis. The mitochondria accomplish this by breaking down glucose and other nutrients in the presence of oxygen, converting the chemical energy stored in these molecules into ATP that the cell can readily use.",
    "key_points": ["ATP production", "cellular respiration", "energy for the cell", "powerhouse of the cell"],
    "explanation": "A complete answer should mention ATP production, the role in providing cellular energy, and explain why mitochondria are called the powerhouse of the cell."
}}"""

    SHORT_ANSWER_MEDIUM_EXAMPLE = """Example for MEDIUM difficulty:
Concept: "Mitochondria have their own DNA and are believed to have originated from ancient bacteria through endosymbiosis"
{{
    "question_text": "Explain why mitochondria having their own DNA supports the endosymbiotic theory.",
    "answer": "The presence of mitochondrial DNA (mtDNA) provides strong evidence for the endosymbiotic theory because it suggests that mitochondria were once independent, free-living organisms. According to this theory, approximately 1.5-2 billion years ago, an ancestral eukaryotic cell engulfed an aerobic bacterium. Instead of being digested, the bacterium survived and formed a mutually beneficial symbiotic relationship with the host cell. Over time, this relationship became permanent, with the bacterium evolving into the mitochondrion we know today. The fact that mtDNA is circular (like bacterial DNA), uses different genetic code in some cases, and replicates independently of the cell's nuclear DNA all support this bacterial origin. Additionally, mitochondria have their own ribosomes that are more similar to bacterial ribosomes than to eukaryotic ribosomes.",
    "key_points": ["independent origin", "ancient bacteria", "symbiotic relationship", "engulfment by early cells", "circular DNA like bacteria", "independent replication"],
    "explanation": "The answer should connect the presence of mitochondrial DNA to evidence for the endosymbiotic origin of mitochondria, explaining the evolutionary history and providing supporting evidence."
}}"""

    SHORT_ANSWER_HARD_EXAMPLE = """Example for HARD difficulty:
Concept: "Mitochondrial dysfunction is linked to aging and various diseases including Parkinson's and Alzheimer's"
{{
    "question_text": "Analyze how mitochondrial dysfunction could contribute to the development of neurodegenerative diseases.",
    "answer": "Mitochondrial dysfunction contributes to neurodegenerative diseases through multiple interconnected mechanisms. First, impaired mitochondria produce less ATP, which is critical for neurons that have extremely high energy demands due to their constant electrical signaling and synaptic activity. When energy production fails, neurons cannot maintain their membrane potentials or support neurotransmitter synthesis and release. Second, dysfunctional mitochondria generate excessive reactive oxygen species (ROS), leading to oxidative stress that damages proteins, lipids, and DNA. This oxidative damage accumulates over time and is particularly harmful to neurons, which have limited regenerative capacity. Third, mitochondrial dysfunction impairs calcium buffering, leading to calcium overload that can trigger excitotoxicity and activate cell death pathways. Fourth, damaged mitochondria can release pro-apoptotic factors like cytochrome c, initiating programmed cell death. In Parkinson's disease specifically, mutations in genes like PINK1 and Parkin, which are involved in mitochondrial quality control, lead to accumulation of damaged mitochondria in dopaminergic neurons. In Alzheimer's disease, amyloid-beta has been shown to accumulate in mitochondria and impair their function, creating a vicious cycle of damage.",
    "key_points": ["reduced ATP production", "oxidative stress/ROS", "high neuronal energy demands", "cell death pathways", "limited neuronal regeneration", "calcium dysregulation", "specific disease mechanisms"],
    "explanation": "A strong answer should connect mitochondrial function to neuronal vulnerability, explain the cascade of effects leading to neurodegeneration, and ideally mention specific disease mechanisms."
}}"""

    # =========================================================================
    # ESSAY QUESTION PROMPTS
    # =========================================================================
    
    ESSAY_USER_TEMPLATE = """Generate a {difficulty} essay question about the following concept.

CONCEPT: {concept_text}
CONCEPT TYPE: {concept_type}
CONTEXT: {context}

Requirements:
1. Create an open-ended question requiring extended response
2. The question should encourage critical thinking and analysis
3. Match the {difficulty} difficulty level
4. Provide a rubric with key points to cover

Return your response in this exact JSON format:
{{
    "question_text": "The essay question text here",
    "answer": "A model answer or outline of expected response",
    "rubric": {{
        "excellent": "Description of an excellent response",
        "good": "Description of a good response",
        "satisfactory": "Description of a satisfactory response",
        "needs_improvement": "Description of a response needing improvement"
    }},
    "key_points": ["Major point 1", "Major point 2", "Major point 3"],
    "explanation": "Guidance on what the question is testing"
}}

{examples}"""

    ESSAY_EASY_EXAMPLE = """Example for EASY difficulty:
Concept: "The water cycle describes how water moves through the environment via evaporation, condensation, and precipitation"
{{
    "question_text": "Describe the three main stages of the water cycle and explain how water moves through each stage.",
    "answer": "The water cycle consists of evaporation, condensation, and precipitation. During evaporation, heat from the sun causes water from oceans, lakes, and rivers to change from liquid to water vapor and rise into the atmosphere. In condensation, the water vapor cools as it rises and forms tiny water droplets that cluster together to form clouds. Finally, precipitation occurs when water droplets in clouds become too heavy and fall back to Earth as rain, snow, sleet, or hail, where the cycle begins again.",
    "rubric": {{
        "excellent": "Clearly explains all three stages with accurate details and shows understanding of the continuous nature of the cycle",
        "good": "Explains all three stages correctly but may lack some detail",
        "satisfactory": "Identifies the three stages but explanation is incomplete",
        "needs_improvement": "Missing stages or contains significant inaccuracies"
    }},
    "key_points": ["Evaporation - water to vapor", "Condensation - vapor to droplets/clouds", "Precipitation - water returns to Earth", "Continuous cycle"],
    "explanation": "This question tests basic understanding and recall of the water cycle stages."
}}"""

    ESSAY_MEDIUM_EXAMPLE = """Example for MEDIUM difficulty:
Concept: "Climate change is affecting the water cycle by increasing evaporation rates and altering precipitation patterns"
{{
    "question_text": "Analyze how climate change is affecting the water cycle and discuss the potential consequences for different regions of the world.",
    "answer": "Climate change affects the water cycle in several ways. Rising temperatures increase evaporation rates from oceans and land surfaces, putting more water vapor into the atmosphere. This leads to more intense precipitation events in some regions while other areas experience prolonged droughts. Polar regions see accelerated ice melt, contributing to sea level rise. Tropical regions may experience stronger hurricanes due to warmer ocean temperatures. Arid regions face desertification as evaporation exceeds precipitation. These changes affect agriculture, water supplies, and ecosystems globally.",
    "rubric": {{
        "excellent": "Thoroughly analyzes multiple effects on the water cycle with specific regional examples and discusses interconnected consequences",
        "good": "Explains several effects with some regional examples",
        "satisfactory": "Identifies basic effects but lacks depth or regional specificity",
        "needs_improvement": "Superficial treatment or significant misconceptions"
    }},
    "key_points": ["Increased evaporation", "Changed precipitation patterns", "Regional variations", "Consequences for water resources", "Impact on ecosystems"],
    "explanation": "This question tests ability to apply knowledge of the water cycle to analyze real-world climate impacts."
}}"""

    ESSAY_HARD_EXAMPLE = """Example for HARD difficulty:
Concept: "Geoengineering proposals to address climate change include solar radiation management and carbon dioxide removal"
{{
    "question_text": "Critically evaluate the potential benefits and risks of using geoengineering approaches to mitigate climate change effects on the water cycle. Consider both solar radiation management and carbon dioxide removal strategies in your analysis.",
    "answer": "Geoengineering approaches present complex trade-offs for water cycle management. Solar radiation management (SRM), such as stratospheric aerosol injection, could reduce global temperatures but may disrupt monsoon patterns and regional precipitation, potentially causing droughts in some areas while flooding others. The termination shock if SRM were suddenly stopped could cause rapid climate shifts. Carbon dioxide removal (CDR) approaches like ocean iron fertilization could affect marine ecosystems and ocean chemistry, while bioenergy with carbon capture requires vast land areas that could compete with agriculture and affect local water cycles. Both approaches raise governance questions about who decides implementation and bears the risks. A comprehensive evaluation must weigh the risks of inaction against the uncertainties of intervention, considering regional equity and intergenerational justice.",
    "rubric": {{
        "excellent": "Provides sophisticated analysis of both approaches with nuanced discussion of trade-offs, regional impacts, governance issues, and ethical considerations",
        "good": "Analyzes both approaches with clear discussion of benefits and risks",
        "satisfactory": "Addresses both approaches but analysis lacks depth or misses key considerations",
        "needs_improvement": "One-sided analysis or significant gaps in understanding"
    }},
    "key_points": ["SRM mechanisms and risks", "CDR mechanisms and risks", "Regional precipitation impacts", "Governance and equity issues", "Comparison with inaction", "Uncertainty and reversibility"],
    "explanation": "This question tests ability to synthesize knowledge, evaluate complex trade-offs, and consider ethical dimensions of scientific interventions."
}}"""

    # =========================================================================
    # DISTRACTOR GENERATION PROMPTS
    # =========================================================================
    
    DISTRACTOR_SYSTEM_PROMPT = """You are an expert at creating plausible but incorrect answer options for multiple choice questions.

Your task is to generate distractors (wrong answers) that:
1. Are related to the topic but clearly incorrect
2. Represent common misconceptions or errors
3. Are similar in length and style to the correct answer
4. Do not overlap with or be too similar to the correct answer
5. Are distinct from each other

You MUST respond with valid JSON only."""

    DISTRACTOR_USER_TEMPLATE = """Generate {count} plausible distractors for the following multiple choice question.

QUESTION: {question_text}
CORRECT ANSWER: {correct_answer}
CONCEPT: {concept_text}
RELATED CONCEPTS: {related_concepts}

Requirements:
1. Each distractor should be plausible but clearly incorrect
2. Distractors should be distinct from each other and the correct answer
3. Use related concepts to create believable wrong answers
4. Match the style and length of the correct answer

Return your response in this exact JSON format:
{{
    "distractors": [
        "First distractor option",
        "Second distractor option",
        "Third distractor option"
    ],
    "explanations": [
        "Why distractor 1 is wrong",
        "Why distractor 2 is wrong",
        "Why distractor 3 is wrong"
    ]
}}"""

    # =========================================================================
    # HELPER METHODS FOR PROMPT CONSTRUCTION
    # =========================================================================
    
    @classmethod
    def get_system_prompt(cls) -> str:
        """
        Get the system prompt for question generation.
        
        Returns:
            The system prompt string
        """
        return cls.SYSTEM_PROMPT
    
    @classmethod
    def get_mcq_example(cls, difficulty: DifficultyLevel) -> str:
        """
        Get the appropriate MCQ example for the given difficulty level.
        
        Args:
            difficulty: The difficulty level
            
        Returns:
            The example string for the difficulty level
        """
        examples = {
            DifficultyLevel.EASY: cls.MCQ_EASY_EXAMPLE,
            DifficultyLevel.MEDIUM: cls.MCQ_MEDIUM_EXAMPLE,
            DifficultyLevel.HARD: cls.MCQ_HARD_EXAMPLE,
        }
        return examples.get(difficulty, cls.MCQ_MEDIUM_EXAMPLE)
    
    @classmethod
    def get_short_answer_example(cls, difficulty: DifficultyLevel) -> str:
        """
        Get the appropriate short answer example for the given difficulty level.
        
        Args:
            difficulty: The difficulty level
            
        Returns:
            The example string for the difficulty level
        """
        examples = {
            DifficultyLevel.EASY: cls.SHORT_ANSWER_EASY_EXAMPLE,
            DifficultyLevel.MEDIUM: cls.SHORT_ANSWER_MEDIUM_EXAMPLE,
            DifficultyLevel.HARD: cls.SHORT_ANSWER_HARD_EXAMPLE,
        }
        return examples.get(difficulty, cls.SHORT_ANSWER_MEDIUM_EXAMPLE)
    
    @classmethod
    def get_essay_example(cls, difficulty: DifficultyLevel) -> str:
        """
        Get the appropriate essay example for the given difficulty level.
        
        Args:
            difficulty: The difficulty level
            
        Returns:
            The example string for the difficulty level
        """
        examples = {
            DifficultyLevel.EASY: cls.ESSAY_EASY_EXAMPLE,
            DifficultyLevel.MEDIUM: cls.ESSAY_MEDIUM_EXAMPLE,
            DifficultyLevel.HARD: cls.ESSAY_HARD_EXAMPLE,
        }
        return examples.get(difficulty, cls.ESSAY_MEDIUM_EXAMPLE)
    
    @classmethod
    def build_mcq_prompt(
        cls,
        concept_text: str,
        concept_type: str,
        context: str,
        difficulty: DifficultyLevel
    ) -> str:
        """
        Build a complete MCQ generation prompt.
        
        Args:
            concept_text: The concept text to generate a question about
            concept_type: The type of concept (term, definition, etc.)
            context: Additional context about the concept
            difficulty: The difficulty level for the question
            
        Returns:
            The formatted user prompt string
        """
        example = cls.get_mcq_example(difficulty)
        return cls.MCQ_USER_TEMPLATE.format(
            difficulty=difficulty.value.upper(),
            concept_text=concept_text,
            concept_type=concept_type,
            context=context,
            examples=example
        )
    
    @classmethod
    def build_short_answer_prompt(
        cls,
        concept_text: str,
        concept_type: str,
        context: str,
        difficulty: DifficultyLevel
    ) -> str:
        """
        Build a complete short answer generation prompt.
        
        Args:
            concept_text: The concept text to generate a question about
            concept_type: The type of concept (term, definition, etc.)
            context: Additional context about the concept
            difficulty: The difficulty level for the question
            
        Returns:
            The formatted user prompt string
        """
        example = cls.get_short_answer_example(difficulty)
        return cls.SHORT_ANSWER_USER_TEMPLATE.format(
            difficulty=difficulty.value.upper(),
            concept_text=concept_text,
            concept_type=concept_type,
            context=context,
            examples=example
        )
    
    @classmethod
    def build_essay_prompt(
        cls,
        concept_text: str,
        concept_type: str,
        context: str,
        difficulty: DifficultyLevel
    ) -> str:
        """
        Build a complete essay question generation prompt.
        
        Args:
            concept_text: The concept text to generate a question about
            concept_type: The type of concept (term, definition, etc.)
            context: Additional context about the concept
            difficulty: The difficulty level for the question
            
        Returns:
            The formatted user prompt string
        """
        example = cls.get_essay_example(difficulty)
        return cls.ESSAY_USER_TEMPLATE.format(
            difficulty=difficulty.value.upper(),
            concept_text=concept_text,
            concept_type=concept_type,
            context=context,
            examples=example
        )
    
    @classmethod
    def build_prompt(
        cls,
        concept_text: str,
        concept_type: str,
        context: str,
        question_type: QuestionType,
        difficulty: DifficultyLevel
    ) -> str:
        """
        Build a prompt for the specified question type and difficulty.
        
        Args:
            concept_text: The concept text to generate a question about
            concept_type: The type of concept (term, definition, etc.)
            context: Additional context about the concept
            question_type: The type of question to generate
            difficulty: The difficulty level for the question
            
        Returns:
            The formatted user prompt string
            
        Raises:
            ValueError: If an unsupported question type is provided
        """
        if question_type == QuestionType.MULTIPLE_CHOICE:
            return cls.build_mcq_prompt(concept_text, concept_type, context, difficulty)
        elif question_type == QuestionType.SHORT_ANSWER:
            return cls.build_short_answer_prompt(concept_text, concept_type, context, difficulty)
        elif question_type == QuestionType.ESSAY:
            return cls.build_essay_prompt(concept_text, concept_type, context, difficulty)
        else:
            raise ValueError(f"Unsupported question type: {question_type}")
    
    @classmethod
    def build_distractor_prompt(
        cls,
        question_text: str,
        correct_answer: str,
        concept_text: str,
        related_concepts: List[str],
        count: int = 3
    ) -> tuple:
        """
        Build a prompt for generating distractors for MCQ questions.
        
        Args:
            question_text: The question text
            correct_answer: The correct answer
            concept_text: The main concept
            related_concepts: List of related concepts for context
            count: Number of distractors to generate (default: 3)
            
        Returns:
            Tuple of (system_prompt, user_prompt)
        """
        related_str = ", ".join(related_concepts) if related_concepts else "None provided"
        user_prompt = cls.DISTRACTOR_USER_TEMPLATE.format(
            count=count,
            question_text=question_text,
            correct_answer=correct_answer,
            concept_text=concept_text,
            related_concepts=related_str
        )
        return (cls.DISTRACTOR_SYSTEM_PROMPT, user_prompt)


# =========================================================================
# JSON OUTPUT FORMAT SPECIFICATIONS
# =========================================================================

# These constants define the expected JSON output structure for each question type
# They can be used for validation and documentation purposes

MCQ_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["question_text", "options", "correct_answer", "explanation"],
    "properties": {
        "question_text": {
            "type": "string",
            "description": "The question text"
        },
        "options": {
            "type": "object",
            "description": "Answer options labeled A, B, C, D",
            "properties": {
                "A": {"type": "string"},
                "B": {"type": "string"},
                "C": {"type": "string"},
                "D": {"type": "string"}
            },
            "required": ["A", "B", "C", "D"]
        },
        "correct_answer": {
            "type": "string",
            "enum": ["A", "B", "C", "D"],
            "description": "The letter of the correct answer"
        },
        "explanation": {
            "type": "string",
            "description": "Explanation of why the answer is correct"
        }
    }
}

SHORT_ANSWER_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["question_text", "answer", "key_points", "explanation"],
    "properties": {
        "question_text": {
            "type": "string",
            "description": "The question text"
        },
        "answer": {
            "type": "string",
            "description": "The expected answer (1-3 sentences)"
        },
        "key_points": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Key points that should be mentioned in the answer"
        },
        "explanation": {
            "type": "string",
            "description": "Additional context about what makes a good answer"
        }
    }
}

ESSAY_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["question_text", "answer", "rubric", "key_points", "explanation"],
    "properties": {
        "question_text": {
            "type": "string",
            "description": "The essay question text"
        },
        "answer": {
            "type": "string",
            "description": "A model answer or outline"
        },
        "rubric": {
            "type": "object",
            "description": "Grading rubric",
            "properties": {
                "excellent": {"type": "string"},
                "good": {"type": "string"},
                "satisfactory": {"type": "string"},
                "needs_improvement": {"type": "string"}
            }
        },
        "key_points": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Major points that should be covered"
        },
        "explanation": {
            "type": "string",
            "description": "Guidance on what the question is testing"
        }
    }
}

DISTRACTOR_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["distractors", "explanations"],
    "properties": {
        "distractors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of distractor options"
        },
        "explanations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Explanations for why each distractor is wrong"
        }
    }
}


# =========================================================================
# QUESTION GENERATOR CLASS
# =========================================================================


class QuestionGenerator:
    """
    Generates questions from concepts using AWS Bedrock Claude 3.5 Sonnet.
    
    This class provides methods to generate questions of various types and
    difficulty levels from extracted concepts. It uses the QuestionGeneratorPrompts
    class for prompt templates and BedrockClient for LLM interactions.
    
    Attributes:
        bedrock_client: BedrockClient instance for API calls
        temperature: Sampling temperature for creative generation (default: 0.7)
        max_tokens: Maximum tokens for response (default: 4096)
    
    Requirements: 7.1, 7.2, 7.3, 7.4
    """
    
    # Default configuration
    DEFAULT_TEMPERATURE = 0.7  # Higher temperature for creative question generation
    DEFAULT_MAX_TOKENS = 4096
    
    def __init__(
        self,
        bedrock_client: Optional["BedrockClient"] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS
    ):
        """
        Initialize QuestionGenerator.
        
        Args:
            bedrock_client: Optional BedrockClient instance. If not provided,
                           a new instance will be created.
            temperature: Sampling temperature for generation (default: 0.7)
            max_tokens: Maximum tokens for response (default: 4096)
        """
        if bedrock_client is None:
            from src.utils.bedrock_client import BedrockClient
            self.bedrock_client = BedrockClient()
        else:
            self.bedrock_client = bedrock_client
        
        self.temperature = temperature
        self.max_tokens = max_tokens
    
    def generate_question(
        self,
        concept: Concept,
        question_type: QuestionType,
        difficulty: DifficultyLevel
    ) -> Optional[Question]:
        """
        Generate a single question from a concept.
        
        Args:
            concept: The concept to generate a question about
            question_type: The type of question to generate
            difficulty: The difficulty level for the question
        
        Returns:
            A Question object if successful, None if generation fails
        
        Requirements: 7.1, 7.2, 7.3
        """
        try:
            logger.debug(
                f"Generating {difficulty.value} {question_type.value} question "
                f"for concept: {concept.text[:50]}..."
            )
            
            # Build the prompt using QuestionGeneratorPrompts
            user_prompt = QuestionGeneratorPrompts.build_prompt(
                concept_text=concept.text,
                concept_type=concept.concept_type.value,
                context=concept.context,
                question_type=question_type,
                difficulty=difficulty
            )
            
            system_prompt = QuestionGeneratorPrompts.get_system_prompt()
            
            # Call Bedrock API
            response_text = self.bedrock_client.invoke_with_text(
                prompt=user_prompt,
                system=system_prompt,
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            
            # Parse the response into a Question object
            question = self._parse_question_response(
                response_text=response_text,
                question_type=question_type,
                difficulty=difficulty,
                source_concept=concept
            )
            
            if question:
                logger.info(
                    f"Successfully generated {question_type.value} question: "
                    f"{question.text[:50]}..."
                )
            
            return question
            
        except Exception as e:
            logger.error(f"Failed to generate question: {e}")
            return None
    
    def generate_questions(
        self,
        concepts: List[Concept],
        question_type: QuestionType,
        difficulty: DifficultyLevel,
        count: int
    ) -> List[Question]:
        """
        Generate multiple questions from a list of concepts.
        
        Args:
            concepts: List of concepts to generate questions from
            question_type: The type of questions to generate
            difficulty: The difficulty level for the questions
            count: Number of questions to generate
        
        Returns:
            List of Question objects (may be fewer than count if generation fails)
        
        Requirements: 7.1, 7.2, 7.3, 7.4
        """
        if not concepts:
            logger.warning("No concepts provided for question generation")
            return []
        
        if count <= 0:
            logger.warning(f"Invalid count: {count}")
            return []
        
        logger.info(
            f"Generating {count} {difficulty.value} {question_type.value} questions "
            f"from {len(concepts)} concepts"
        )
        
        questions = []
        concept_index = 0
        attempts = 0
        max_attempts = count * 3  # Allow some retries
        
        while len(questions) < count and attempts < max_attempts:
            # Cycle through concepts
            concept = concepts[concept_index % len(concepts)]
            concept_index += 1
            attempts += 1
            
            question = self.generate_question(
                concept=concept,
                question_type=question_type,
                difficulty=difficulty
            )
            
            if question:
                questions.append(question)
        
        logger.info(f"Generated {len(questions)} questions (requested: {count})")
        return questions
    
    def generate_by_type(
        self,
        concept: Concept,
        question_types: List[QuestionType],
        difficulty: DifficultyLevel
    ) -> List[Question]:
        """
        Generate questions of multiple types from a single concept.
        
        Args:
            concept: The concept to generate questions about
            question_types: List of question types to generate
            difficulty: The difficulty level for all questions
        
        Returns:
            List of Question objects (one for each type that succeeds)
        
        Requirements: 7.1, 7.2, 7.3
        """
        if not question_types:
            logger.warning("No question types provided")
            return []
        
        logger.info(
            f"Generating {len(question_types)} question types for concept: "
            f"{concept.text[:50]}..."
        )
        
        questions = []
        
        for question_type in question_types:
            question = self.generate_question(
                concept=concept,
                question_type=question_type,
                difficulty=difficulty
            )
            
            if question:
                questions.append(question)
        
        logger.info(f"Generated {len(questions)} questions of different types")
        return questions
    
    def _parse_question_response(
        self,
        response_text: str,
        question_type: QuestionType,
        difficulty: DifficultyLevel,
        source_concept: Concept
    ) -> Optional[Question]:
        """
        Parse the LLM response into a Question object.
        
        Handles JSON parsing with fallback for malformed responses.
        
        Args:
            response_text: Raw text response from the LLM
            question_type: The expected question type
            difficulty: The expected difficulty level
            source_concept: The source concept for the question
        
        Returns:
            A Question object if parsing succeeds, None otherwise
        """
        try:
            # Try to extract JSON from the response
            json_data = self._extract_json(response_text)
            
            if json_data is None:
                logger.warning("Could not extract JSON from response")
                return self._fallback_parse(
                    response_text, question_type, difficulty, source_concept
                )
            
            # Parse based on question type
            if question_type == QuestionType.MULTIPLE_CHOICE:
                return self._parse_mcq_response(
                    json_data, difficulty, source_concept
                )
            elif question_type == QuestionType.SHORT_ANSWER:
                return self._parse_short_answer_response(
                    json_data, difficulty, source_concept
                )
            elif question_type == QuestionType.ESSAY:
                return self._parse_essay_response(
                    json_data, difficulty, source_concept
                )
            else:
                logger.error(f"Unknown question type: {question_type}")
                return None
                
        except Exception as e:
            logger.error(f"Error parsing question response: {e}")
            return self._fallback_parse(
                response_text, question_type, difficulty, source_concept
            )
    
    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Extract JSON from text, handling markdown code blocks.
        
        Args:
            text: Raw text that may contain JSON
        
        Returns:
            Parsed JSON dict or None if extraction fails
        """
        text = text.strip()
        
        # Handle markdown code blocks
        if "```" in text:
            # Try to extract JSON from code block
            json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
            if json_match:
                text = json_match.group(1).strip()
        
        # Try to find JSON object in text
        # Look for content between first { and last }
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            json_str = text[start_idx:end_idx + 1]
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.debug(f"JSON decode error: {e}")
        
        # Try parsing the whole text as JSON
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None
    
    def _parse_mcq_response(
        self,
        data: Dict[str, Any],
        difficulty: DifficultyLevel,
        source_concept: Concept
    ) -> Optional[Question]:
        """
        Parse MCQ response data into a Question object.
        
        Args:
            data: Parsed JSON data
            difficulty: The difficulty level
            source_concept: The source concept
        
        Returns:
            A Question object or None if required fields are missing
        """
        question_text = data.get("question_text", "").strip()
        if not question_text:
            logger.warning("MCQ response missing question_text")
            return None
        
        # Extract options
        options_data = data.get("options", {})
        if isinstance(options_data, dict):
            # Options as dict with A, B, C, D keys
            options = []
            for key in ["A", "B", "C", "D"]:
                if key in options_data:
                    options.append(options_data[key])
        elif isinstance(options_data, list):
            options = options_data
        else:
            options = []
        
        if len(options) < 2:
            logger.warning(f"MCQ response has insufficient options: {len(options)}")
            return None
        
        # Extract correct answer
        correct_answer = data.get("correct_answer", "")
        explanation = data.get("explanation", "").strip()
        answer_key = None
        
        if correct_answer:
            # If correct_answer is a letter (A, B, C, D), get the actual answer text
            if correct_answer in ["A", "B", "C", "D"] and isinstance(options_data, dict):
                answer_text = options_data.get(correct_answer, correct_answer)
                # Include both the answer letter and explanation for detailed answer key
                if explanation:
                    answer_key = f"Correct Answer: {correct_answer}) {answer_text}\n\nExplanation: {explanation}"
                else:
                    answer_key = f"Correct Answer: {correct_answer}) {answer_text}"
            else:
                answer_key = correct_answer
                if explanation:
                    answer_key = f"{correct_answer}\n\nExplanation: {explanation}"
        
        return Question(
            id=str(uuid.uuid4()),
            text=question_text,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=difficulty,
            source_concept=source_concept,
            options=options,
            answer_key=answer_key,
            points=self._get_points_for_difficulty(difficulty)
        )
    
    def _parse_short_answer_response(
        self,
        data: Dict[str, Any],
        difficulty: DifficultyLevel,
        source_concept: Concept
    ) -> Optional[Question]:
        """
        Parse short answer response data into a Question object.
        
        Args:
            data: Parsed JSON data
            difficulty: The difficulty level
            source_concept: The source concept
        
        Returns:
            A Question object or None if required fields are missing
        """
        question_text = data.get("question_text", "").strip()
        if not question_text:
            logger.warning("Short answer response missing question_text")
            return None
        
        answer = data.get("answer", "").strip()
        key_points = data.get("key_points", [])
        explanation = data.get("explanation", "").strip()
        
        # Build comprehensive answer key
        answer_parts = []
        if answer:
            answer_parts.append(f"Answer: {answer}")
        if key_points:
            answer_parts.append(f"\nKey Points to Include:")
            for i, point in enumerate(key_points, 1):
                answer_parts.append(f"  {i}. {point}")
        if explanation:
            answer_parts.append(f"\nGrading Note: {explanation}")
        
        answer_key = "\n".join(answer_parts) if answer_parts else answer
        
        return Question(
            id=str(uuid.uuid4()),
            text=question_text,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=difficulty,
            source_concept=source_concept,
            options=None,
            answer_key=answer_key if answer_key else None,
            points=self._get_points_for_difficulty(difficulty)
        )
    
    def _parse_essay_response(
        self,
        data: Dict[str, Any],
        difficulty: DifficultyLevel,
        source_concept: Concept
    ) -> Optional[Question]:
        """
        Parse essay response data into a Question object.
        
        Args:
            data: Parsed JSON data
            difficulty: The difficulty level
            source_concept: The source concept
        
        Returns:
            A Question object or None if required fields are missing
        """
        question_text = data.get("question_text", "").strip()
        if not question_text:
            logger.warning("Essay response missing question_text")
            return None
        
        answer = data.get("answer", "").strip()
        
        # For essays, we might want to include rubric info in the answer key
        rubric = data.get("rubric", {})
        key_points = data.get("key_points", [])
        
        # Build a comprehensive answer key
        answer_parts = []
        if answer:
            answer_parts.append(f"Model Answer: {answer}")
        if key_points:
            answer_parts.append(f"Key Points: {', '.join(key_points)}")
        
        answer_key = "\n".join(answer_parts) if answer_parts else None
        
        return Question(
            id=str(uuid.uuid4()),
            text=question_text,
            question_type=QuestionType.ESSAY,
            difficulty=difficulty,
            source_concept=source_concept,
            options=None,
            answer_key=answer_key,
            points=self._get_points_for_difficulty(difficulty, is_essay=True)
        )
    
    def _fallback_parse(
        self,
        response_text: str,
        question_type: QuestionType,
        difficulty: DifficultyLevel,
        source_concept: Concept
    ) -> Optional[Question]:
        """
        Fallback parsing when JSON extraction fails.
        
        Attempts to extract question text from the response using heuristics.
        
        Args:
            response_text: Raw response text
            question_type: The expected question type
            difficulty: The difficulty level
            source_concept: The source concept
        
        Returns:
            A Question object if extraction succeeds, None otherwise
        """
        logger.info("Attempting fallback parsing for malformed response")
        
        # Try to find question text patterns
        question_patterns = [
            r'"question_text"\s*:\s*"([^"]+)"',
            r'Question:\s*(.+?)(?:\n|$)',
            r'\*\*Question\*\*:\s*(.+?)(?:\n|$)',
        ]
        
        question_text = None
        for pattern in question_patterns:
            match = re.search(pattern, response_text, re.IGNORECASE)
            if match:
                question_text = match.group(1).strip()
                break
        
        if not question_text:
            # Last resort: use first non-empty line that looks like a question
            lines = response_text.strip().split('\n')
            for line in lines:
                line = line.strip()
                if line and '?' in line and len(line) > 10:
                    question_text = line
                    break
        
        if not question_text:
            logger.warning("Fallback parsing failed to extract question text")
            return None
        
        # For MCQ, try to extract options
        options = None
        if question_type == QuestionType.MULTIPLE_CHOICE:
            options = self._extract_options_fallback(response_text)
        
        # Try to extract answer
        answer_key = self._extract_answer_fallback(response_text)
        
        return Question(
            id=str(uuid.uuid4()),
            text=question_text,
            question_type=question_type,
            difficulty=difficulty,
            source_concept=source_concept,
            options=options,
            answer_key=answer_key,
            points=self._get_points_for_difficulty(
                difficulty, 
                is_essay=(question_type == QuestionType.ESSAY)
            )
        )
    
    def _extract_options_fallback(self, text: str) -> Optional[List[str]]:
        """
        Extract MCQ options from text using fallback patterns.
        
        Args:
            text: Response text
        
        Returns:
            List of options or None
        """
        options = []
        
        # Try to find options with A), B), C), D) or A., B., C., D. patterns
        option_patterns = [
            r'["\']?A["\']?\s*[:\)\.]\s*["\']?([^"\n]+)["\']?',
            r'["\']?B["\']?\s*[:\)\.]\s*["\']?([^"\n]+)["\']?',
            r'["\']?C["\']?\s*[:\)\.]\s*["\']?([^"\n]+)["\']?',
            r'["\']?D["\']?\s*[:\)\.]\s*["\']?([^"\n]+)["\']?',
        ]
        
        for pattern in option_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                option = match.group(1).strip().rstrip('",')
                if option:
                    options.append(option)
        
        return options if len(options) >= 2 else None
    
    def _extract_answer_fallback(self, text: str) -> Optional[str]:
        """
        Extract answer from text using fallback patterns.
        
        Args:
            text: Response text
        
        Returns:
            Answer string or None
        """
        answer_patterns = [
            r'"correct_answer"\s*:\s*"([^"]+)"',
            r'"answer"\s*:\s*"([^"]+)"',
            r'Correct Answer:\s*(.+?)(?:\n|$)',
            r'Answer:\s*(.+?)(?:\n|$)',
        ]
        
        for pattern in answer_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _get_points_for_difficulty(
        self,
        difficulty: DifficultyLevel,
        is_essay: bool = False
    ) -> int:
        """
        Get point value based on difficulty level.
        
        Args:
            difficulty: The difficulty level
            is_essay: Whether this is an essay question (essays get more points)
        
        Returns:
            Point value for the question
        """
        base_points = {
            DifficultyLevel.EASY: 1,
            DifficultyLevel.MEDIUM: 2,
            DifficultyLevel.HARD: 3,
        }
        
        points = base_points.get(difficulty, 1)
        
        # Essays get double points
        if is_essay:
            points *= 2
        
        return points
    
    # Temperature for distractor generation (higher for diversity)
    DISTRACTOR_TEMPERATURE = 0.8
    
    def create_distractors(
        self,
        question_text: str,
        correct_answer: str,
        concept: Concept,
        related_concepts: List[Concept],
        count: int = 3
    ) -> List[str]:
        """
        Generate plausible distractors (wrong answers) for multiple choice questions.
        
        Uses Claude 3.5 Sonnet with temperature=0.8 for diverse distractor generation.
        Distractors are plausible but clearly incorrect answers that are related to
        the topic and similar in style/length to the correct answer.
        
        Args:
            question_text: The question text
            correct_answer: The correct answer
            concept: The main concept the question is about
            related_concepts: List of related concepts for context
            count: Number of distractors to generate (default: 3)
        
        Returns:
            List of distractor strings (wrong answers). Returns empty list on failure.
            All distractors are guaranteed to be:
            - Distinct from each other
            - Distinct from the correct answer
            - Non-empty strings
        
        Requirements: 7.5
        """
        if count <= 0:
            logger.warning(f"Invalid distractor count: {count}")
            return []
        
        if not question_text or not correct_answer:
            logger.warning("Missing question_text or correct_answer for distractor generation")
            return []
        
        try:
            logger.debug(
                f"Generating {count} distractors for question: {question_text[:50]}..."
            )
            
            # Extract related concept texts for the prompt
            related_concept_texts = [c.text for c in related_concepts] if related_concepts else []
            
            # Build the prompt using QuestionGeneratorPrompts
            system_prompt, user_prompt = QuestionGeneratorPrompts.build_distractor_prompt(
                question_text=question_text,
                correct_answer=correct_answer,
                concept_text=concept.text,
                related_concepts=related_concept_texts,
                count=count
            )
            
            # Call Bedrock API with higher temperature for diversity
            response_text = self.bedrock_client.invoke_with_text(
                prompt=user_prompt,
                system=system_prompt,
                max_tokens=self.max_tokens,
                temperature=self.DISTRACTOR_TEMPERATURE  # 0.8 for diverse generation
            )
            
            # Parse the response
            distractors = self._parse_distractor_response(
                response_text=response_text,
                correct_answer=correct_answer,
                count=count
            )
            
            if distractors:
                logger.info(
                    f"Successfully generated {len(distractors)} distractors"
                )
            else:
                logger.warning("No valid distractors generated")
            
            return distractors
            
        except Exception as e:
            logger.error(f"Failed to generate distractors: {e}")
            return []
    
    def _parse_distractor_response(
        self,
        response_text: str,
        correct_answer: str,
        count: int
    ) -> List[str]:
        """
        Parse the distractor generation response from Claude.
        
        Ensures all distractors are distinct from each other and the correct answer.
        
        Args:
            response_text: Raw text response from the LLM
            correct_answer: The correct answer to exclude
            count: Maximum number of distractors to return
        
        Returns:
            List of valid, distinct distractor strings
        """
        try:
            # Try to extract JSON from the response
            json_data = self._extract_json(response_text)
            
            if json_data is None:
                logger.warning("Could not extract JSON from distractor response")
                return self._fallback_parse_distractors(response_text, correct_answer, count)
            
            # Extract distractors array
            raw_distractors = json_data.get("distractors", [])
            
            if not isinstance(raw_distractors, list):
                logger.warning(f"Expected distractors array, got: {type(raw_distractors)}")
                return self._fallback_parse_distractors(response_text, correct_answer, count)
            
            # Validate and deduplicate distractors
            valid_distractors = self._validate_distractors(
                raw_distractors=raw_distractors,
                correct_answer=correct_answer,
                count=count
            )
            
            return valid_distractors
            
        except Exception as e:
            logger.error(f"Error parsing distractor response: {e}")
            return self._fallback_parse_distractors(response_text, correct_answer, count)
    
    def _validate_distractors(
        self,
        raw_distractors: List[Any],
        correct_answer: str,
        count: int
    ) -> List[str]:
        """
        Validate and deduplicate distractors.
        
        Ensures:
        - All distractors are non-empty strings
        - All distractors are distinct from each other
        - All distractors are distinct from the correct answer
        
        Args:
            raw_distractors: List of raw distractor values
            correct_answer: The correct answer to exclude
            count: Maximum number of distractors to return
        
        Returns:
            List of valid, distinct distractor strings
        """
        valid_distractors = []
        seen_normalized = set()
        
        # Normalize correct answer for comparison
        correct_normalized = correct_answer.strip().lower()
        seen_normalized.add(correct_normalized)
        
        for distractor in raw_distractors:
            # Skip non-string values
            if not isinstance(distractor, str):
                continue
            
            # Clean and validate
            distractor = distractor.strip()
            if not distractor:
                continue
            
            # Check for duplicates (case-insensitive)
            distractor_normalized = distractor.lower()
            if distractor_normalized in seen_normalized:
                logger.debug(f"Skipping duplicate distractor: {distractor[:30]}...")
                continue
            
            # Add to valid list
            seen_normalized.add(distractor_normalized)
            valid_distractors.append(distractor)
            
            # Stop if we have enough
            if len(valid_distractors) >= count:
                break
        
        return valid_distractors
    
    def _fallback_parse_distractors(
        self,
        response_text: str,
        correct_answer: str,
        count: int
    ) -> List[str]:
        """
        Fallback parsing for distractor responses when JSON extraction fails.
        
        Attempts to extract distractors using pattern matching.
        
        Args:
            response_text: Raw response text
            correct_answer: The correct answer to exclude
            count: Maximum number of distractors to return
        
        Returns:
            List of extracted distractor strings
        """
        logger.info("Attempting fallback parsing for distractor response")
        
        raw_distractors = []
        
        # Try to find distractors in various formats
        patterns = [
            # JSON-like format
            r'"distractors"\s*:\s*\[\s*"([^"]+)"',
            # Numbered list format
            r'(?:^|\n)\s*\d+[\.\)]\s*(.+?)(?:\n|$)',
            # Bullet point format
            r'(?:^|\n)\s*[-•]\s*(.+?)(?:\n|$)',
            # "First distractor", "Second distractor" format
            r'(?:First|Second|Third|1st|2nd|3rd)\s+(?:distractor|option)[:\s]+(.+?)(?:\n|$)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, response_text, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                if isinstance(match, str):
                    cleaned = match.strip().rstrip('",')
                    if cleaned and len(cleaned) > 2:
                        raw_distractors.append(cleaned)
        
        # Validate and deduplicate
        return self._validate_distractors(
            raw_distractors=raw_distractors,
            correct_answer=correct_answer,
            count=count
        )
