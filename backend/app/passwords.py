"""Password hashing shared by authentication and offline account provisioning."""

from argon2 import PasswordHasher

hasher = PasswordHasher()
