# Create: tests/test_ai_model.py
import unittest
import torch
from backend_ai.ai.model_rnn_blstm import RNN_BLSTM_Model

class TestAIModel(unittest.TestCase):
    def test_model_forward(self):
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        model = RNN_BLSTM_Model(input_size=6, hidden_size=64, num_layers=2).to(device)
        dummy_input = torch.randn(16, 10, 6).to(device)
        output = model(dummy_input)
        self.assertEqual(output.shape, (16, 6))

    def test_predictor_with_checkpoints(self):
        from backend_ai.ai.predictor import predictor_instance
        self.assertTrue(predictor_instance.has_blstm_weights)
        self.assertTrue(predictor_instance.has_lstm_weights)

        # Test single bandwidth prediction
        bw = predictor_instance.predict([20.0, 30.0, 45.0, 55.0, 70.0])
        self.assertIsInstance(bw, float)
        self.assertGreater(bw, 0.0)

        # Test 6-class QoS prediction
        qos = predictor_instance.predict_qos_classes()
        self.assertIn("qos1", qos)
        self.assertIn("total_demand", qos)
        self.assertGreater(qos["total_demand"], 0.0)

if __name__ == '__main__':
    unittest.main()
