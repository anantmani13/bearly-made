from typing import Tuple
import torch
import torch.nn as nn
import torch.nn.functional as F

class AttentionPooling(nn.Module):
    """Additive self-attention pooling over recurrent states."""

    def __init__(self, hidden_dim: int):
        super().__init__()
        self.w_proj = nn.Linear(hidden_dim, hidden_dim)
        self.u_context = nn.Linear(hidden_dim, 1, bias=False)

    def forward(self, h: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        # h: (batch_size, seq_len, hidden_dim)
        score = torch.tanh(self.w_proj(h)) # (batch, seq, hidden)
        attn_weights = F.softmax(self.u_context(score), dim=1) # (batch, seq, 1)
        pooled = torch.sum(attn_weights * h, dim=1) # (batch, hidden)
        return pooled, attn_weights

class BiGRUSentenceTagger(nn.Module):
    """
    2-Layer Bidirectional GRU with Additive Self-Attention Pooling Head.
    Operates on dense sentence vector representations or sequences of token embeddings.
    """

    def __init__(
        self,
        input_dim: int = 384,
        hidden_dim: int = 128,
        num_layers: int = 2,
        num_classes: int = 7,
        dropout: float = 0.3
    ):
        super().__init__()
        self.input_proj = nn.Sequential(
            nn.Linear(input_dim, input_dim),
            nn.LayerNorm(input_dim),
            nn.ReLU()
        )
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            bidirectional=True,
            dropout=dropout if num_layers > 1 else 0.0
        )
        self.attention = AttentionPooling(hidden_dim * 2)
        self.classifier = nn.Sequential(
            nn.Linear(hidden_dim * 2, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, num_classes)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (batch_size, input_dim) -> unsqueeze to (batch_size, 1, input_dim)
        if x.dim() == 2:
            x = x.unsqueeze(1)
        proj = self.input_proj(x)
        gru_out, _ = self.gru(proj) # (batch_size, seq_len, hidden_dim * 2)
        pooled, _ = self.attention(gru_out) # (batch_size, hidden_dim * 2)
        logits = self.classifier(pooled) # (batch_size, num_classes)
        return logits
