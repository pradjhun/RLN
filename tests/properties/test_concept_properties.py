"""Property-based tests for Concept and ContentAnalyzer using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the ContentAnalyzer component for concept extraction.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from unittest.mock import Mock

from src.processing.content_analyzer import ContentAnalyzer
from src.models.chunk import Chunk
from src.models.concept import Concept
from src.models.enums import ConceptType
from src.utils.bedrock_client import BedrockClient


# Hypothesis strategies for generating test data

@st.composite
def raw_concept_data(draw):
    """
    Generate raw concept data as would be returned by BedrockClient.
    
    This generates concept dictionaries with various relevance scores,
    including valid, invalid, and edge case values.
    """
    text = draw(st.text(min_size=1, max_size=100, alphabet=st.characters(
        min_codepoint=32, max_codepoint=126  # Printable ASCII
    )))
    
    # Generate relevance scores including invalid values
    relevance_score = draw(st.one_of(
        # Valid scores in [0.0, 1.0]
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        # Invalid scores: negative
        st.floats(min_value=-100.0, max_value=-0.001, allow_nan=False, allow_infinity=False),
        # Invalid scores: above 1.0
        st.floats(min_value=1.001, max_value=100.0, allow_nan=False, allow_infinity=False),
        # Edge cases: exactly 0.0 and 1.0
        st.just(0.0),
        st.just(1.0),
    ))
    
    concept_type = draw(st.sampled_from(["term", "definition", "relationship", "process", "unknown"]))
    context = draw(st.text(min_size=0, max_size=200, alphabet=st.characters(
        min_codepoint=32, max_codepoint=126
    )))
    source_chunk_id = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(
        min_codepoint=97, max_codepoint=122  # a-z
    )))
    
    return {
        "text": text,
        "relevance_score": relevance_score,
        "concept_type": concept_type,
        "context": context,
        "source_chunk_id": source_chunk_id
    }


@st.composite
def raw_concept_with_non_numeric_score(draw):
    """
    Generate raw concept data with non-numeric relevance scores.
    
    This tests edge cases where the API returns invalid score types.
    """
    text = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(
        min_codepoint=97, max_codepoint=122  # a-z
    )))
    
    # Non-numeric relevance scores
    relevance_score = draw(st.one_of(
        st.text(min_size=1, max_size=20),  # Random strings
        st.just(None),  # None value
        st.just("not_a_number"),
        st.just(""),
        st.lists(st.integers(), min_size=0, max_size=3),  # Lists
        st.dictionaries(st.text(max_size=5), st.integers(), max_size=2),  # Dicts
    ))
    
    return {
        "text": text,
        "relevance_score": relevance_score,
        "concept_type": "term",
        "context": "Test context",
        "source_chunk_id": "test-chunk"
    }


@st.composite
def sample_chunk_strategy(draw):
    """Generate a sample Chunk for testing."""
    chunk_id = draw(st.text(min_size=5, max_size=20, alphabet=st.characters(
        min_codepoint=97, max_codepoint=122  # a-z
    )))
    content = draw(st.text(min_size=10, max_size=500, alphabet=st.characters(
        min_codepoint=32, max_codepoint=126  # Printable ASCII
    )))
    
    # Ensure content is not just whitespace
    assume(content.strip())
    
    return Chunk(
        id=chunk_id,
        content=content,
        start_position=0,
        end_position=len(content),
        depth=0,
        parent_id=None,
        children=[]
    )


# Property 13: Concept Relevance Score Validity

@pytest.mark.property
@given(
    raw_concepts=st.lists(raw_concept_data(), min_size=1, max_size=10),
    chunk=sample_chunk_strategy()
)
@settings(max_examples=20, deadline=None)
def test_concept_relevance_score_validity(raw_concepts, chunk):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity**
    
    **Validates: Requirements 6.2**
    
    For any concept extracted from content, the relevance score must be in the 
    range [0.0, 1.0]. This property tests that the ContentAnalyzer always produces
    valid relevance scores, even when the raw data from the API contains invalid values.
    
    The ContentAnalyzer should:
    1. Clamp scores above 1.0 to 1.0
    2. Clamp scores below 0.0 to 0.0
    3. Handle non-numeric scores by defaulting to 0.5
    """
    # Create mock BedrockClient that returns our generated raw concepts
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.extract_concepts.return_value = raw_concepts
    
    # Create analyzer with mock client
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Analyze the chunk
    concepts = analyzer.analyze_chunk(chunk)
    
    # Property: All extracted concepts must have relevance scores in [0.0, 1.0]
    for concept in concepts:
        assert isinstance(concept, Concept), \
            f"Expected Concept object, got {type(concept)}"
        
        assert isinstance(concept.relevance_score, float), \
            f"Relevance score should be float, got {type(concept.relevance_score)}"
        
        assert 0.0 <= concept.relevance_score <= 1.0, \
            f"Relevance score {concept.relevance_score} is outside valid range [0.0, 1.0]"


@pytest.mark.property
@given(
    raw_concepts=st.lists(raw_concept_with_non_numeric_score(), min_size=1, max_size=5),
    chunk=sample_chunk_strategy()
)
@settings(max_examples=20, deadline=None)
def test_concept_relevance_score_validity_non_numeric(raw_concepts, chunk):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity (Non-Numeric)**
    
    **Validates: Requirements 6.2**
    
    Test that non-numeric relevance scores (strings, None, lists, dicts) are handled
    gracefully and result in valid scores in [0.0, 1.0].
    """
    # Create mock BedrockClient that returns our generated raw concepts
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.extract_concepts.return_value = raw_concepts
    
    # Create analyzer with mock client
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Analyze the chunk
    concepts = analyzer.analyze_chunk(chunk)
    
    # Property: All extracted concepts must have relevance scores in [0.0, 1.0]
    # Even when raw data has non-numeric scores
    for concept in concepts:
        assert isinstance(concept, Concept), \
            f"Expected Concept object, got {type(concept)}"
        
        assert isinstance(concept.relevance_score, float), \
            f"Relevance score should be float, got {type(concept.relevance_score)}"
        
        assert 0.0 <= concept.relevance_score <= 1.0, \
            f"Relevance score {concept.relevance_score} is outside valid range [0.0, 1.0]"


@pytest.mark.property
@given(
    score=st.floats(allow_nan=False, allow_infinity=False)
)
@settings(max_examples=20, deadline=None)
def test_relevance_score_clamping_property(score):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity (Clamping)**
    
    **Validates: Requirements 6.2**
    
    Test that the _validate_relevance_score method correctly clamps any float value
    to the valid range [0.0, 1.0].
    """
    # Create analyzer with mock client (we'll test the internal method directly)
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Call the internal validation method
    validated_score = analyzer._validate_relevance_score(score)
    
    # Property: Result must be in [0.0, 1.0]
    assert isinstance(validated_score, float), \
        f"Validated score should be float, got {type(validated_score)}"
    
    assert 0.0 <= validated_score <= 1.0, \
        f"Validated score {validated_score} is outside valid range [0.0, 1.0]"
    
    # Additional property: If original score was valid, it should be preserved
    if 0.0 <= score <= 1.0:
        assert validated_score == score, \
            f"Valid score {score} was modified to {validated_score}"
    
    # Additional property: Scores above 1.0 should be clamped to 1.0
    if score > 1.0:
        assert validated_score == 1.0, \
            f"Score {score} above 1.0 should be clamped to 1.0, got {validated_score}"
    
    # Additional property: Scores below 0.0 should be clamped to 0.0
    if score < 0.0:
        assert validated_score == 0.0, \
            f"Score {score} below 0.0 should be clamped to 0.0, got {validated_score}"


@pytest.mark.property
@given(
    num_concepts=st.integers(min_value=1, max_value=20),
    chunk=sample_chunk_strategy()
)
@settings(max_examples=20, deadline=None)
def test_all_concepts_have_valid_scores_after_processing(num_concepts, chunk):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity (Batch)**
    
    **Validates: Requirements 6.2**
    
    Test that when processing multiple concepts, ALL concepts in the result
    have valid relevance scores in [0.0, 1.0].
    """
    # Generate raw concepts with a mix of valid and invalid scores
    raw_concepts = []
    for i in range(num_concepts):
        # Mix of valid, too high, too low, and edge case scores
        if i % 4 == 0:
            score = 0.5  # Valid
        elif i % 4 == 1:
            score = 1.5 + i * 0.1  # Too high
        elif i % 4 == 2:
            score = -0.5 - i * 0.1  # Too low
        else:
            score = float(i % 2)  # Edge cases: 0.0 or 1.0
        
        raw_concepts.append({
            "text": f"Concept {i}",
            "relevance_score": score,
            "concept_type": "term",
            "context": f"Context for concept {i}",
            "source_chunk_id": chunk.id
        })
    
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.extract_concepts.return_value = raw_concepts
    
    # Create analyzer and process
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    concepts = analyzer.analyze_chunk(chunk)
    
    # Property: ALL concepts must have valid scores
    assert len(concepts) == num_concepts, \
        f"Expected {num_concepts} concepts, got {len(concepts)}"
    
    for i, concept in enumerate(concepts):
        assert 0.0 <= concept.relevance_score <= 1.0, \
            f"Concept {i} has invalid relevance score: {concept.relevance_score}"


@pytest.mark.property
@given(
    edge_score=st.sampled_from([0.0, 1.0, 0.5, 0.001, 0.999])
)
@settings(max_examples=20, deadline=None)
def test_edge_case_relevance_scores(edge_score):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity (Edge Cases)**
    
    **Validates: Requirements 6.2**
    
    Test that edge case relevance scores (0.0, 1.0, values very close to boundaries)
    are handled correctly and preserved.
    """
    # Create a chunk
    chunk = Chunk(
        id="edge-test-chunk",
        content="Test content for edge case relevance scores.",
        start_position=0,
        end_position=45,
        depth=0,
        parent_id=None,
        children=[]
    )
    
    # Create raw concept with edge case score
    raw_concepts = [{
        "text": "Edge case concept",
        "relevance_score": edge_score,
        "concept_type": "term",
        "context": "Testing edge cases",
        "source_chunk_id": "edge-test-chunk"
    }]
    
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.extract_concepts.return_value = raw_concepts
    
    # Create analyzer and process
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    concepts = analyzer.analyze_chunk(chunk)
    
    # Property: Edge case scores should be preserved exactly
    assert len(concepts) == 1, f"Expected 1 concept, got {len(concepts)}"
    assert concepts[0].relevance_score == edge_score, \
        f"Edge case score {edge_score} was modified to {concepts[0].relevance_score}"


@pytest.mark.property
@given(
    string_score=st.text(min_size=1, max_size=10, alphabet="0123456789.")
)
@settings(max_examples=20, deadline=None)
def test_string_numeric_relevance_scores(string_score):
    """
    **Feature: question-paper-generation, Property 13: Concept Relevance Score Validity (String Numbers)**
    
    **Validates: Requirements 6.2**
    
    Test that string representations of numbers are properly converted and validated.
    """
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Call the internal validation method with string score
    validated_score = analyzer._validate_relevance_score(string_score)
    
    # Property: Result must always be in [0.0, 1.0]
    assert isinstance(validated_score, float), \
        f"Validated score should be float, got {type(validated_score)}"
    
    assert 0.0 <= validated_score <= 1.0, \
        f"Validated score {validated_score} is outside valid range [0.0, 1.0]"
    
    # If the string was a valid float, check it was handled correctly
    try:
        parsed = float(string_score)
        if 0.0 <= parsed <= 1.0:
            assert validated_score == parsed, \
                f"Valid string score '{string_score}' ({parsed}) was modified to {validated_score}"
        elif parsed > 1.0:
            assert validated_score == 1.0, \
                f"String score '{string_score}' ({parsed}) above 1.0 should be clamped to 1.0"
        elif parsed < 0.0:
            assert validated_score == 0.0, \
                f"String score '{string_score}' ({parsed}) below 0.0 should be clamped to 0.0"
    except ValueError:
        # Invalid string should default to 0.5
        assert validated_score == 0.5, \
            f"Invalid string score '{string_score}' should default to 0.5, got {validated_score}"


# =============================================================================
# Property 14: Concept Aggregation Completeness
# =============================================================================

@st.composite
def concept_strategy(draw):
    """
    Generate a valid Concept object for testing aggregation.
    
    This generates concepts with unique or potentially duplicate text values
    and valid relevance scores.
    """
    # Generate concept text - use a limited alphabet to increase chance of duplicates
    text = draw(st.text(
        min_size=1, 
        max_size=30, 
        alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z
    ))
    
    # Generate valid relevance score in [0.0, 1.0]
    relevance_score = draw(st.floats(
        min_value=0.0, 
        max_value=1.0, 
        allow_nan=False, 
        allow_infinity=False
    ))
    
    # Generate concept type
    concept_type = draw(st.sampled_from([
        ConceptType.TERM, 
        ConceptType.DEFINITION, 
        ConceptType.RELATIONSHIP, 
        ConceptType.PROCESS
    ]))
    
    # Generate context and source chunk id
    context = draw(st.text(
        min_size=0, 
        max_size=50, 
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)
    ))
    source_chunk_id = draw(st.text(
        min_size=1, 
        max_size=20, 
        alphabet=st.characters(min_codepoint=97, max_codepoint=122)
    ))
    
    return Concept(
        text=text,
        relevance_score=relevance_score,
        concept_type=concept_type,
        context=context,
        source_chunk_id=source_chunk_id
    )


@st.composite
def concept_list_strategy(draw, min_size=0, max_size=10):
    """Generate a list of Concept objects."""
    return draw(st.lists(concept_strategy(), min_size=min_size, max_size=max_size))


@st.composite
def multiple_concept_lists_strategy(draw, min_lists=1, max_lists=5, min_concepts=0, max_concepts=10):
    """Generate multiple lists of concepts for aggregation testing."""
    num_lists = draw(st.integers(min_value=min_lists, max_value=max_lists))
    return [
        draw(concept_list_strategy(min_size=min_concepts, max_size=max_concepts))
        for _ in range(num_lists)
    ]


@pytest.mark.property
@given(concept_lists=multiple_concept_lists_strategy(min_lists=1, max_lists=5, min_concepts=1, max_concepts=10))
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_completeness(concept_lists):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness**
    
    **Validates: Requirements 6.3**
    
    For any set of concepts aggregated from multiple chunks, no concept should be lost
    (unless it's a duplicate). The aggregated result should contain all unique concepts
    from all input lists.
    
    This property verifies:
    1. All unique concept texts are present in the result
    2. No concept text appears more than once in the result
    3. For duplicates, the highest relevance score is preserved
    4. Result is sorted by relevance score (highest first)
    """
    # Create analyzer with mock client (we're testing aggregation, not LLM calls)
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate the concepts
    aggregated = analyzer.aggregate_concepts(concept_lists)
    
    # Flatten all input concepts
    all_input_concepts = []
    for concept_list in concept_lists:
        all_input_concepts.extend(concept_list)
    
    # Skip if no input concepts
    if not all_input_concepts:
        assert aggregated == [], "Empty input should produce empty output"
        return
    
    # Build a map of unique concept texts (case-insensitive) to their highest relevance score
    expected_unique_texts = {}  # normalized_text -> highest_score
    for concept in all_input_concepts:
        normalized_text = concept.text.lower().strip()
        if not normalized_text:
            continue  # Skip empty text concepts
        if normalized_text not in expected_unique_texts:
            expected_unique_texts[normalized_text] = concept.relevance_score
        else:
            # Keep the highest score for duplicates
            expected_unique_texts[normalized_text] = max(
                expected_unique_texts[normalized_text],
                concept.relevance_score
            )
    
    # Property 1: All unique concept texts are present in the result
    aggregated_texts = {c.text.lower().strip() for c in aggregated}
    for expected_text in expected_unique_texts.keys():
        assert expected_text in aggregated_texts, \
            f"Unique concept text '{expected_text}' was lost during aggregation"
    
    # Property 2: No concept text appears more than once in the result
    aggregated_text_list = [c.text.lower().strip() for c in aggregated]
    assert len(aggregated_text_list) == len(set(aggregated_text_list)), \
        f"Duplicate concept texts found in aggregated result: {aggregated_text_list}"
    
    # Property 3: For duplicates, the highest relevance score is preserved
    for concept in aggregated:
        normalized_text = concept.text.lower().strip()
        if normalized_text in expected_unique_texts:
            expected_score = expected_unique_texts[normalized_text]
            assert concept.relevance_score == expected_score, \
                f"Concept '{concept.text}' has score {concept.relevance_score}, " \
                f"expected highest score {expected_score}"
    
    # Property 4: Result is sorted by relevance score (highest first)
    for i in range(len(aggregated) - 1):
        assert aggregated[i].relevance_score >= aggregated[i + 1].relevance_score, \
            f"Concepts not sorted by relevance: {aggregated[i].relevance_score} < {aggregated[i + 1].relevance_score}"


@pytest.mark.property
@given(concept_lists=multiple_concept_lists_strategy(min_lists=2, max_lists=5, min_concepts=0, max_concepts=5))
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_no_loss(concept_lists):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness (No Loss)**
    
    **Validates: Requirements 6.3**
    
    Test that no concepts are lost during aggregation - the count of unique concepts
    in the output should equal the count of unique concept texts in the input.
    """
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate the concepts
    aggregated = analyzer.aggregate_concepts(concept_lists)
    
    # Count unique concept texts in input (case-insensitive, excluding empty)
    all_input_concepts = []
    for concept_list in concept_lists:
        all_input_concepts.extend(concept_list)
    
    unique_input_texts = {
        c.text.lower().strip() 
        for c in all_input_concepts 
        if c.text.strip()  # Exclude empty text
    }
    
    # Property: Number of aggregated concepts equals number of unique input texts
    assert len(aggregated) == len(unique_input_texts), \
        f"Expected {len(unique_input_texts)} unique concepts, got {len(aggregated)}"


@pytest.mark.property
@given(
    base_text=st.text(min_size=3, max_size=20, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
    scores=st.lists(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False), min_size=2, max_size=10)
)
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_keeps_highest_score(base_text, scores):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness (Highest Score)**
    
    **Validates: Requirements 6.3**
    
    Test that when multiple concepts have the same text (case-insensitive),
    the aggregated result keeps the concept with the highest relevance score.
    """
    # Skip if base_text is empty after stripping
    assume(base_text.strip())
    
    # Create multiple concepts with the same text but different scores
    concepts = []
    for i, score in enumerate(scores):
        # Vary the case to test case-insensitive matching
        if i % 2 == 0:
            text = base_text.upper()
        else:
            text = base_text.lower()
        
        concepts.append(Concept(
            text=text,
            relevance_score=score,
            concept_type=ConceptType.TERM,
            context=f"Context {i}",
            source_chunk_id=f"chunk-{i}"
        ))
    
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate the concepts (as a single list)
    aggregated = analyzer.aggregate_concepts([concepts])
    
    # Property: Should have exactly one concept (all are duplicates)
    assert len(aggregated) == 1, \
        f"Expected 1 concept after deduplication, got {len(aggregated)}"
    
    # Property: The kept concept should have the highest score
    expected_max_score = max(scores)
    assert aggregated[0].relevance_score == expected_max_score, \
        f"Expected highest score {expected_max_score}, got {aggregated[0].relevance_score}"


@pytest.mark.property
@given(concept_lists=st.lists(st.just([]), min_size=0, max_size=5))
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_empty_lists(concept_lists):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness (Empty Lists)**
    
    **Validates: Requirements 6.3**
    
    Test that aggregating empty concept lists produces an empty result.
    """
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate empty lists
    aggregated = analyzer.aggregate_concepts(concept_lists)
    
    # Property: Empty input should produce empty output
    assert aggregated == [], \
        f"Expected empty result for empty input, got {len(aggregated)} concepts"


@pytest.mark.property
@given(concepts=concept_list_strategy(min_size=1, max_size=15))
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_single_list(concepts):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness (Single List)**
    
    **Validates: Requirements 6.3**
    
    Test that aggregating a single concept list correctly deduplicates and sorts.
    """
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate single list
    aggregated = analyzer.aggregate_concepts([concepts])
    
    # Count unique texts in input (case-insensitive, excluding empty)
    unique_input_texts = {
        c.text.lower().strip() 
        for c in concepts 
        if c.text.strip()
    }
    
    # Property: Number of aggregated concepts equals number of unique input texts
    assert len(aggregated) == len(unique_input_texts), \
        f"Expected {len(unique_input_texts)} unique concepts, got {len(aggregated)}"
    
    # Property: Result is sorted by relevance score (highest first)
    for i in range(len(aggregated) - 1):
        assert aggregated[i].relevance_score >= aggregated[i + 1].relevance_score, \
            f"Concepts not sorted: {aggregated[i].relevance_score} < {aggregated[i + 1].relevance_score}"


@pytest.mark.property
@given(
    concepts1=concept_list_strategy(min_size=1, max_size=5),
    concepts2=concept_list_strategy(min_size=1, max_size=5)
)
@settings(max_examples=20, deadline=None)
def test_concept_aggregation_preserves_all_unique(concepts1, concepts2):
    """
    **Feature: question-paper-generation, Property 14: Concept Aggregation Completeness (Preservation)**
    
    **Validates: Requirements 6.3**
    
    Test that aggregating two concept lists preserves all unique concepts from both lists.
    """
    # Create analyzer with mock client
    mock_bedrock_client = Mock(spec=BedrockClient)
    analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
    
    # Aggregate two lists
    aggregated = analyzer.aggregate_concepts([concepts1, concepts2])
    
    # Get all unique texts from both lists
    all_concepts = concepts1 + concepts2
    unique_texts = {
        c.text.lower().strip() 
        for c in all_concepts 
        if c.text.strip()
    }
    
    # Get aggregated texts
    aggregated_texts = {c.text.lower().strip() for c in aggregated}
    
    # Property: All unique texts from input should be in output
    for text in unique_texts:
        assert text in aggregated_texts, \
            f"Unique concept '{text}' was lost during aggregation"
    
    # Property: No extra texts should appear in output
    for text in aggregated_texts:
        assert text in unique_texts, \
            f"Unexpected concept '{text}' appeared in aggregated result"
