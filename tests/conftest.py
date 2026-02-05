"""Shared pytest fixtures and configuration."""

import pytest
from hypothesis import settings, Verbosity


# Configure Hypothesis settings
settings.register_profile("default", max_examples=100, deadline=None)
settings.register_profile("ci", max_examples=1000, deadline=None)
settings.register_profile("dev", max_examples=10, deadline=None, verbosity=Verbosity.verbose)

# Load the default profile
settings.load_profile("default")


@pytest.fixture
def sample_text_content():
    """Sample text content for testing."""
    return """Introduction to Photosynthesis

Photosynthesis is the process by which plants convert light energy into chemical energy. This process occurs in the chloroplasts of plant cells.

The light-dependent reactions occur in the thylakoid membranes. These reactions capture light energy and convert it to ATP and NADPH.

The Calvin cycle uses ATP and NADPH to fix carbon dioxide into glucose. This process occurs in the stroma of the chloroplast."""


@pytest.fixture
def sample_book_metadata():
    """Sample book metadata for testing."""
    return {
        "title": "Introduction to Biology",
        "author": "Test Author",
    }
