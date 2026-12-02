"""CPU inference for the pinned MiniLM checkpoint when PyTorch cannot load."""

import json

import numpy as np
from safetensors.numpy import load_file
from scipy.special import ndtr
from threadpoolctl import threadpool_limits
from tokenizers import Tokenizer


class NumpyMiniLM:
    cache_revision = b"numpy-minilm-v1"

    def __init__(self, model_dir):
        # MiniLM uses many small matrix products. A single BLAS thread saves
        # thread scheduling overhead and leaves CPU time for concurrent requests.
        self.blas_limits = threadpool_limits(limits=1, user_api="blas")
        config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        self.heads = config["num_attention_heads"]
        self.layers = config["num_hidden_layers"]
        self.epsilon = config["layer_norm_eps"]
        sentence_config = json.loads(
            (model_dir / "sentence_bert_config.json").read_text(encoding="utf-8")
        )
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=sentence_config["max_seq_length"])
        # Each sentence runs separately, so omit padding from attention and pooling.
        self.tokenizer.no_padding()
        self.weights = load_file(str(model_dir / "model.safetensors"))

    def linear(self, values, name):
        return values @ self.weights[name + ".weight"].T + self.weights[name + ".bias"]

    def layer_norm(self, values, name):
        centered = values - values.mean(axis=-1, keepdims=True)
        variance = np.square(centered).mean(axis=-1, keepdims=True)
        return (
            centered / np.sqrt(variance + self.epsilon) * self.weights[name + ".weight"]
            + self.weights[name + ".bias"]
        )

    def encode(self, texts, *, normalize_embeddings):
        vectors = []
        for tokens in self.tokenizer.encode_batch(texts):
            prefix = "embeddings."
            length = len(tokens.ids)
            hidden = (
                self.weights[prefix + "word_embeddings.weight"][tokens.ids]
                + self.weights[prefix + "position_embeddings.weight"][:length]
                + self.weights[prefix + "token_type_embeddings.weight"][tokens.type_ids]
            )
            hidden = self.layer_norm(hidden, prefix + "LayerNorm")

            for layer in range(self.layers):
                prefix = f"encoder.layer.{layer}."
                attention = prefix + "attention."
                query, key, value = [
                    self.linear(hidden, attention + "self." + part)
                    .reshape(length, self.heads, -1)
                    .transpose(1, 0, 2)
                    for part in ("query", "key", "value")
                ]
                logits = (query @ key.swapaxes(-1, -2)) / np.float32(np.sqrt(query.shape[-1]))
                probabilities = np.exp(logits - logits.max(axis=-1, keepdims=True))
                probabilities /= probabilities.sum(axis=-1, keepdims=True)
                context = (probabilities @ value).transpose(1, 0, 2).reshape(hidden.shape)
                hidden = self.layer_norm(
                    hidden + self.linear(context, attention + "output.dense"),
                    attention + "output.LayerNorm",
                )
                intermediate = self.linear(hidden, prefix + "intermediate.dense")
                activated = intermediate * ndtr(intermediate)
                hidden = self.layer_norm(
                    hidden + self.linear(activated, prefix + "output.dense"),
                    prefix + "output.LayerNorm",
                )

            pooled = hidden.mean(axis=0)
            if normalize_embeddings:
                pooled /= np.linalg.norm(pooled)
            vectors.append(pooled)

        return np.stack(vectors)

