"""
AI Sub-package Initialization
"""

from backend_ai.ai.features import (
    FEATURE_MODES,
    FEATURE_INPUT_SIZES,
    SCALE_MODES,
    FeatureScaler,
    WindowMaxScaler,
    extract_feature_matrix,
    scaler_from_dict,
    validate_feature_mode,
    validate_scale_mode,
)
from backend_ai.ai.model import GRUForecaster
from backend_ai.ai.predictor import (
    TrafficPredictor,
    predictor_instance,
    PredictionService,
    prediction_service,
)

__all__ = [
    "FEATURE_MODES",
    "FEATURE_INPUT_SIZES",
    "SCALE_MODES",
    "FeatureScaler",
    "WindowMaxScaler",
    "extract_feature_matrix",
    "scaler_from_dict",
    "validate_feature_mode",
    "validate_scale_mode",
    "GRUForecaster",
    "TrafficPredictor",
    "predictor_instance",
    "PredictionService",
    "prediction_service",
]
