import torch
import torch.nn as nn

class RNN_BLSTM_Model(nn.Module):
    def __init__(self, input_size=6, hidden_size=64, num_layers=2):
        super(RNN_BLSTM_Model, self).__init__()
        self.rnn = nn.RNN(input_size, hidden_size, num_layers=1, batch_first=True)
        self.blstm = nn.LSTM(hidden_size, hidden_size, num_layers=num_layers, batch_first=True, bidirectional=True)
        self.fc = nn.Linear(hidden_size * 2, 6)

    def forward(self, x):
        out_rnn, _ = self.rnn(x)
        out_blstm, _ = self.blstm(out_rnn)
        return self.fc(out_blstm[:, -1, :])
