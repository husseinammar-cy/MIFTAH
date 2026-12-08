"""MIFTAH shared primitives: Ed25519 signing and strict sudoers rendering.

Used by BOTH the backend (to sign grants) and the agent (to verify them),
so the two sides can never disagree about what a valid grant looks like.
Developed by HUSSEIN AMMAR.
"""
