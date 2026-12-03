"""零依赖 hash embedding，用于纯向量检索 baseline。

不是语义模型，只用于建立可复现的工程基线：
- 中文：字符 unigram + bigram；
- 英文/数字：按词切分；
- 每个 token 用 BLAKE2b 哈希到固定维度，带正负号；
- 向量做 L2 归一化，检索用余弦相似度。

后续可以替换为 OpenAI / BGE embedding，接口保持不变。
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata

ASCII_RE = re.compile(r"[a-z0-9]+")
CHINESE_RE = re.compile(r"[\u4e00-\u9fff]+")


class HashEmbedder:
    def __init__(self, dim: int = 256):
        if dim <= 0:
            raise ValueError("dim 必须为正整数")
        self.dim = dim

    def tokenize(self, text: str) -> list[str]:
        text = unicodedata.normalize("NFKC", text or "").lower()
        tokens = ASCII_RE.findall(text)
        for segment in CHINESE_RE.findall(text):
            if len(segment) == 1:
                tokens.append(segment)
                continue
            tokens.extend(segment[index:index + 2] for index in range(len(segment) - 1))
        return tokens

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in self.tokenize(text):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]
