# config.py
import hashlib

M_BITS = 160  # Chord 160-bit space
SUDOKU_SIZE = 25  # 25x25 sudoku

def hash_func(data: str) -> int:
    """global hash function for consistent hashing in Chord"""
    sha1 = hashlib.sha1(data.encode('utf-8'))
    return int(sha1.hexdigest(), 16) % (2 ** M_BITS)