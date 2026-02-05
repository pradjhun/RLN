"""Unit tests for BedrockClient."""

import json
import pytest
from unittest.mock import Mock, MagicMock, patch
from botocore.exceptions import ClientError

from src.utils.bedrock_client import (
    BedrockClient,
    BedrockError,
    BedrockThrottlingError,
    BedrockTimeoutError,
    BedrockValidationError,
    BedrockModelError,
)


class TestBedrockClientInit:
    """Tests for BedrockClient initialization."""
    
    def test_init_default_region(self):
        """Test initialization with default region."""
        with patch('boto3.client') as mock_boto:
            client = BedrockClient()
            assert client.region_name == "us-east-1"
            # Client should be lazily initialized
            assert client._client is None
    
    def test_init_custom_region(self):
        """Test initialization with custom region."""
        with patch('boto3.client') as mock_boto:
            client = BedrockClient(region_name="us-west-2")
            assert client.region_name == "us-west-2"
    
    def test_lazy_client_initialization(self):
        """Test that boto3 client is lazily initialized."""
        with patch('boto3.client') as mock_boto:
            mock_boto.return_value = Mock()
            client = BedrockClient()
            
            # Client not created yet
            mock_boto.assert_not_called()
            
            # Access client property
            _ = client.client
            
            # Now client should be created
            mock_boto.assert_called_once_with(
                service_name="bedrock-runtime",
                region_name="us-east-1"
            )


class TestBedrockClientInvokeModel:
    """Tests for invoke_model method."""
    
    @pytest.fixture
    def mock_client(self):
        """Create a BedrockClient with mocked boto3 client."""
        with patch('boto3.client') as mock_boto:
            mock_boto3_client = Mock()
            mock_boto.return_value = mock_boto3_client
            client = BedrockClient()
            # Force client initialization
            _ = client.client
            return client, mock_boto3_client
    
    def test_invoke_model_success(self, mock_client):
        """Test successful model invocation."""
        client, mock_boto3_client = mock_client
        
        # Mock response
        mock_response = {
            "content": [{"type": "text", "text": "Hello, world!"}],
            "stop_reason": "end_turn"
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        # Call invoke_model
        messages = [{"role": "user", "content": "Hello"}]
        response = client.invoke_model(messages=messages)
        
        # Verify response
        assert response == mock_response
        
        # Verify API call
        mock_boto3_client.invoke_model.assert_called_once()
        call_args = mock_boto3_client.invoke_model.call_args
        assert call_args.kwargs["modelId"] == BedrockClient.MODEL_ID
        assert call_args.kwargs["contentType"] == "application/json"
    
    def test_invoke_model_with_system_prompt(self, mock_client):
        """Test model invocation with system prompt."""
        client, mock_boto3_client = mock_client
        
        mock_response = {"content": [{"type": "text", "text": "Response"}]}
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        messages = [{"role": "user", "content": "Hello"}]
        client.invoke_model(messages=messages, system="You are helpful.")
        
        # Verify system prompt is included
        call_args = mock_boto3_client.invoke_model.call_args
        body = json.loads(call_args.kwargs["body"])
        assert body["system"] == "You are helpful."
    
    def test_invoke_model_custom_parameters(self, mock_client):
        """Test model invocation with custom parameters."""
        client, mock_boto3_client = mock_client
        
        mock_response = {"content": [{"type": "text", "text": "Response"}]}
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        messages = [{"role": "user", "content": "Hello"}]
        client.invoke_model(
            messages=messages,
            max_tokens=1000,
            temperature=0.7,
            top_p=0.95
        )
        
        # Verify parameters
        call_args = mock_boto3_client.invoke_model.call_args
        body = json.loads(call_args.kwargs["body"])
        assert body["max_tokens"] == 1000
        assert body["temperature"] == 0.7
        assert body["top_p"] == 0.95


class TestBedrockClientRetryLogic:
    """Tests for retry logic with exponential backoff."""
    
    @pytest.fixture
    def mock_client(self):
        """Create a BedrockClient with mocked boto3 client."""
        with patch('boto3.client') as mock_boto:
            mock_boto3_client = Mock()
            mock_boto.return_value = mock_boto3_client
            client = BedrockClient()
            _ = client.client
            return client, mock_boto3_client
    
    def test_retry_on_throttling(self, mock_client):
        """Test retry on ThrottlingException."""
        client, mock_boto3_client = mock_client
        
        # First two calls fail with throttling, third succeeds
        throttle_error = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "InvokeModel"
        )
        mock_response = {"content": [{"type": "text", "text": "Success"}]}
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        
        mock_boto3_client.invoke_model.side_effect = [
            throttle_error,
            throttle_error,
            {"body": mock_body}
        ]
        
        with patch('time.sleep') as mock_sleep:
            messages = [{"role": "user", "content": "Hello"}]
            response = client.invoke_model(messages=messages)
        
        assert response == mock_response
        assert mock_boto3_client.invoke_model.call_count == 3
        assert mock_sleep.call_count == 2
    
    def test_retry_on_timeout(self, mock_client):
        """Test retry on ModelTimeoutException."""
        client, mock_boto3_client = mock_client
        
        timeout_error = ClientError(
            {"Error": {"Code": "ModelTimeoutException", "Message": "Timeout"}},
            "InvokeModel"
        )
        mock_response = {"content": [{"type": "text", "text": "Success"}]}
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        
        mock_boto3_client.invoke_model.side_effect = [
            timeout_error,
            {"body": mock_body}
        ]
        
        with patch('time.sleep'):
            messages = [{"role": "user", "content": "Hello"}]
            response = client.invoke_model(messages=messages)
        
        assert response == mock_response
        assert mock_boto3_client.invoke_model.call_count == 2
    
    def test_max_retries_exceeded_throttling(self, mock_client):
        """Test BedrockThrottlingError after max retries."""
        client, mock_boto3_client = mock_client
        
        throttle_error = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = throttle_error
        
        with patch('time.sleep'):
            messages = [{"role": "user", "content": "Hello"}]
            with pytest.raises(BedrockThrottlingError) as exc_info:
                client.invoke_model(messages=messages)
        
        assert "throttled" in str(exc_info.value).lower()
        assert mock_boto3_client.invoke_model.call_count == 3
    
    def test_max_retries_exceeded_timeout(self, mock_client):
        """Test BedrockTimeoutError after max retries."""
        client, mock_boto3_client = mock_client
        
        timeout_error = ClientError(
            {"Error": {"Code": "ModelTimeoutException", "Message": "Timeout"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = timeout_error
        
        with patch('time.sleep'):
            messages = [{"role": "user", "content": "Hello"}]
            with pytest.raises(BedrockTimeoutError) as exc_info:
                client.invoke_model(messages=messages)
        
        assert "timeout" in str(exc_info.value).lower()
    
    def test_exponential_backoff_delays(self, mock_client):
        """Test that retry delays follow exponential backoff."""
        client, mock_boto3_client = mock_client
        
        throttle_error = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = throttle_error
        
        sleep_calls = []
        with patch('time.sleep', side_effect=lambda x: sleep_calls.append(x)):
            messages = [{"role": "user", "content": "Hello"}]
            with pytest.raises(BedrockThrottlingError):
                client.invoke_model(messages=messages)
        
        # Should have 2 sleep calls (before retry 2 and 3)
        assert len(sleep_calls) == 2
        # First delay should be INITIAL_RETRY_DELAY
        assert sleep_calls[0] == BedrockClient.INITIAL_RETRY_DELAY
        # Second delay should be doubled
        assert sleep_calls[1] == BedrockClient.INITIAL_RETRY_DELAY * 2


class TestBedrockClientErrorHandling:
    """Tests for error handling."""
    
    @pytest.fixture
    def mock_client(self):
        """Create a BedrockClient with mocked boto3 client."""
        with patch('boto3.client') as mock_boto:
            mock_boto3_client = Mock()
            mock_boto.return_value = mock_boto3_client
            client = BedrockClient()
            _ = client.client
            return client, mock_boto3_client
    
    def test_validation_error_no_retry(self, mock_client):
        """Test ValidationException is not retried."""
        client, mock_boto3_client = mock_client
        
        validation_error = ClientError(
            {"Error": {"Code": "ValidationException", "Message": "Invalid input"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = validation_error
        
        messages = [{"role": "user", "content": "Hello"}]
        with pytest.raises(BedrockValidationError) as exc_info:
            client.invoke_model(messages=messages)
        
        assert "validation" in str(exc_info.value).lower()
        # Should not retry
        assert mock_boto3_client.invoke_model.call_count == 1
    
    def test_model_error_no_retry(self, mock_client):
        """Test ModelErrorException is not retried."""
        client, mock_boto3_client = mock_client
        
        model_error = ClientError(
            {"Error": {"Code": "ModelErrorException", "Message": "Model failed"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = model_error
        
        messages = [{"role": "user", "content": "Hello"}]
        with pytest.raises(BedrockModelError):
            client.invoke_model(messages=messages)
        
        assert mock_boto3_client.invoke_model.call_count == 1
    
    def test_access_denied_error(self, mock_client):
        """Test AccessDeniedException handling."""
        client, mock_boto3_client = mock_client
        
        access_error = ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "Access denied"}},
            "InvokeModel"
        )
        mock_boto3_client.invoke_model.side_effect = access_error
        
        messages = [{"role": "user", "content": "Hello"}]
        with pytest.raises(BedrockError) as exc_info:
            client.invoke_model(messages=messages)
        
        assert "access denied" in str(exc_info.value).lower()


class TestBedrockClientHelperMethods:
    """Tests for helper methods."""
    
    def test_extract_text_from_response(self):
        """Test extracting text from API response."""
        with patch('boto3.client'):
            client = BedrockClient()
        
        response = {
            "content": [
                {"type": "text", "text": "Hello "},
                {"type": "text", "text": "world!"}
            ]
        }
        
        text = client.extract_text_from_response(response)
        assert text == "Hello world!"
    
    def test_extract_text_empty_response(self):
        """Test extracting text from empty response."""
        with patch('boto3.client'):
            client = BedrockClient()
        
        response = {"content": []}
        text = client.extract_text_from_response(response)
        assert text == ""
    
    def test_extract_text_no_content(self):
        """Test extracting text when content key is missing."""
        with patch('boto3.client'):
            client = BedrockClient()
        
        response = {}
        text = client.extract_text_from_response(response)
        assert text == ""
    
    def test_create_message(self):
        """Test creating a message dict."""
        with patch('boto3.client'):
            client = BedrockClient()
        
        message = client.create_message("user", "Hello")
        assert message == {"role": "user", "content": "Hello"}
    
    def test_invoke_with_text(self):
        """Test invoke_with_text convenience method."""
        with patch('boto3.client') as mock_boto:
            mock_boto3_client = Mock()
            mock_boto.return_value = mock_boto3_client
            client = BedrockClient()
            
            mock_response = {"content": [{"type": "text", "text": "Response text"}]}
            mock_body = Mock()
            mock_body.read.return_value = json.dumps(mock_response).encode()
            mock_boto3_client.invoke_model.return_value = {"body": mock_body}
            
            result = client.invoke_with_text("Hello", system="Be helpful")
            
            assert result == "Response text"


class TestConceptExtraction:
    """Tests for concept extraction functionality."""
    
    @pytest.fixture
    def mock_client(self):
        """Create a BedrockClient with mocked boto3 client."""
        with patch('boto3.client') as mock_boto:
            mock_boto3_client = Mock()
            mock_boto.return_value = mock_boto3_client
            client = BedrockClient()
            _ = client.client
            return client, mock_boto3_client
    
    def test_extract_concepts_success(self, mock_client):
        """Test successful concept extraction."""
        client, mock_boto3_client = mock_client
        
        # Mock response with valid concepts
        concept_response = {
            "concepts": [
                {
                    "text": "Photosynthesis",
                    "relevance_score": 0.95,
                    "concept_type": "process",
                    "context": "Core biological process"
                },
                {
                    "text": "Chlorophyll",
                    "relevance_score": 0.85,
                    "concept_type": "term",
                    "context": "Green pigment in plants"
                }
            ]
        }
        mock_response = {
            "content": [{"type": "text", "text": json.dumps(concept_response)}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        concepts = client.extract_concepts(
            text="Photosynthesis is the process...",
            chunk_id="chunk-123"
        )
        
        assert len(concepts) == 2
        assert concepts[0]["text"] == "Photosynthesis"
        assert concepts[0]["relevance_score"] == 0.95
        assert concepts[0]["concept_type"] == "process"
        assert concepts[0]["source_chunk_id"] == "chunk-123"
    
    def test_extract_concepts_with_markdown_code_block(self, mock_client):
        """Test parsing concepts from markdown code block response."""
        client, mock_boto3_client = mock_client
        
        concept_json = json.dumps({
            "concepts": [
                {
                    "text": "Test concept",
                    "relevance_score": 0.8,
                    "concept_type": "term",
                    "context": "Test context"
                }
            ]
        })
        # Response wrapped in markdown code block
        response_text = f"```json\n{concept_json}\n```"
        
        mock_response = {
            "content": [{"type": "text", "text": response_text}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        concepts = client.extract_concepts(
            text="Some educational text",
            chunk_id="chunk-456"
        )
        
        assert len(concepts) == 1
        assert concepts[0]["text"] == "Test concept"
    
    def test_extract_concepts_clamps_relevance_score(self, mock_client):
        """Test that relevance scores are clamped to [0.0, 1.0]."""
        client, mock_boto3_client = mock_client
        
        concept_response = {
            "concepts": [
                {
                    "text": "High score",
                    "relevance_score": 1.5,  # Too high
                    "concept_type": "term",
                    "context": "Context"
                },
                {
                    "text": "Low score",
                    "relevance_score": -0.5,  # Too low
                    "concept_type": "term",
                    "context": "Context"
                }
            ]
        }
        mock_response = {
            "content": [{"type": "text", "text": json.dumps(concept_response)}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        concepts = client.extract_concepts(text="Text", chunk_id="chunk-1")
        
        assert concepts[0]["relevance_score"] == 1.0  # Clamped to max
        assert concepts[1]["relevance_score"] == 0.0  # Clamped to min
    
    def test_extract_concepts_normalizes_concept_type(self, mock_client):
        """Test that invalid concept types default to 'term'."""
        client, mock_boto3_client = mock_client
        
        concept_response = {
            "concepts": [
                {
                    "text": "Invalid type",
                    "relevance_score": 0.8,
                    "concept_type": "invalid_type",
                    "context": "Context"
                }
            ]
        }
        mock_response = {
            "content": [{"type": "text", "text": json.dumps(concept_response)}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        concepts = client.extract_concepts(text="Text", chunk_id="chunk-1")
        
        assert concepts[0]["concept_type"] == "term"
    
    def test_extract_concepts_skips_empty_text(self, mock_client):
        """Test that concepts with empty text are skipped."""
        client, mock_boto3_client = mock_client
        
        concept_response = {
            "concepts": [
                {
                    "text": "",  # Empty
                    "relevance_score": 0.8,
                    "concept_type": "term",
                    "context": "Context"
                },
                {
                    "text": "Valid concept",
                    "relevance_score": 0.9,
                    "concept_type": "term",
                    "context": "Context"
                }
            ]
        }
        mock_response = {
            "content": [{"type": "text", "text": json.dumps(concept_response)}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        concepts = client.extract_concepts(text="Text", chunk_id="chunk-1")
        
        assert len(concepts) == 1
        assert concepts[0]["text"] == "Valid concept"
    
    def test_extract_concepts_invalid_json(self, mock_client):
        """Test error handling for invalid JSON response."""
        client, mock_boto3_client = mock_client
        
        mock_response = {
            "content": [{"type": "text", "text": "Not valid JSON"}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        with pytest.raises(ValueError) as exc_info:
            client.extract_concepts(text="Text", chunk_id="chunk-1")
        
        assert "invalid json" in str(exc_info.value).lower()
    
    def test_extract_concepts_no_valid_concepts(self, mock_client):
        """Test error when no valid concepts are extracted."""
        client, mock_boto3_client = mock_client
        
        concept_response = {
            "concepts": [
                {"text": "", "relevance_score": 0.8},  # Empty text
                {"relevance_score": 0.9}  # Missing text
            ]
        }
        mock_response = {
            "content": [{"type": "text", "text": json.dumps(concept_response)}]
        }
        mock_body = Mock()
        mock_body.read.return_value = json.dumps(mock_response).encode()
        mock_boto3_client.invoke_model.return_value = {"body": mock_body}
        
        with pytest.raises(ValueError) as exc_info:
            client.extract_concepts(text="Text", chunk_id="chunk-1")
        
        assert "no valid concepts" in str(exc_info.value).lower()
    
    def test_get_concept_extraction_prompt(self):
        """Test getting concept extraction prompts."""
        with patch('boto3.client'):
            client = BedrockClient()
        
        system_prompt, user_prompt = client.get_concept_extraction_prompt(
            "Sample text about biology"
        )
        
        assert "educational content analyzer" in system_prompt.lower()
        assert "Sample text about biology" in user_prompt
        assert "concepts" in user_prompt.lower()


class TestPromptTemplates:
    """Tests for prompt template constants."""
    
    def test_concept_extraction_system_prompt_exists(self):
        """Test that concept extraction system prompt is defined."""
        assert hasattr(BedrockClient, 'CONCEPT_EXTRACTION_SYSTEM_PROMPT')
        assert len(BedrockClient.CONCEPT_EXTRACTION_SYSTEM_PROMPT) > 0
        assert "concept" in BedrockClient.CONCEPT_EXTRACTION_SYSTEM_PROMPT.lower()
    
    def test_concept_extraction_user_template_exists(self):
        """Test that concept extraction user template is defined."""
        assert hasattr(BedrockClient, 'CONCEPT_EXTRACTION_USER_TEMPLATE')
        assert len(BedrockClient.CONCEPT_EXTRACTION_USER_TEMPLATE) > 0
        assert "{text}" in BedrockClient.CONCEPT_EXTRACTION_USER_TEMPLATE
    
    def test_concept_extraction_user_template_format(self):
        """Test that user template can be formatted."""
        template = BedrockClient.CONCEPT_EXTRACTION_USER_TEMPLATE
        formatted = template.format(text="Sample educational content")
        assert "Sample educational content" in formatted
    
    def test_system_prompt_includes_concept_types(self):
        """Test that system prompt mentions all concept types."""
        prompt = BedrockClient.CONCEPT_EXTRACTION_SYSTEM_PROMPT
        assert "term" in prompt.lower()
        assert "definition" in prompt.lower()
        assert "relationship" in prompt.lower()
        assert "process" in prompt.lower()
    
    def test_system_prompt_includes_json_instruction(self):
        """Test that system prompt instructs JSON output."""
        prompt = BedrockClient.CONCEPT_EXTRACTION_SYSTEM_PROMPT
        assert "json" in prompt.lower()


class TestModelConfiguration:
    """Tests for model configuration constants."""
    
    def test_model_id(self):
        """Test that correct model ID is configured."""
        assert BedrockClient.MODEL_ID == "anthropic.claude-3-5-sonnet-20241022-v2:0"
    
    def test_retry_configuration(self):
        """Test retry configuration values."""
        assert BedrockClient.MAX_RETRIES == 3
        assert BedrockClient.INITIAL_RETRY_DELAY == 1.0
        assert BedrockClient.MAX_RETRY_DELAY == 10.0
        assert BedrockClient.MAX_RETRY_DELAY > BedrockClient.INITIAL_RETRY_DELAY
