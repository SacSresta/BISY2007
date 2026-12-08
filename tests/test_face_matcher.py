import base64
import io

import pytest
from PIL import Image

from face_matcher import FaceInputError, FaceMatcher


def image_data_url(size=(120, 120)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="JPEG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


@pytest.mark.parametrize("value", ["", "https://example.test/a.jpg", "data:image/jpeg;base64,@@@"])
def test_invalid_data_urls_are_rejected(value):
    with pytest.raises(FaceInputError):
        FaceMatcher.extract_template(value)


def test_image_dimensions_are_limited_before_face_matching():
    with pytest.raises(FaceInputError, match="too small"):
        FaceMatcher.extract_template(image_data_url((80, 80)))


def test_image_without_a_face_is_rejected():
    with pytest.raises(FaceInputError, match="No face detected"):
        FaceMatcher.extract_template(image_data_url())
