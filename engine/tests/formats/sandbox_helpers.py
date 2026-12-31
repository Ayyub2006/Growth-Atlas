"""Top-level functions the sandbox can pickle and run in a spawned worker."""

import os
import time


def add(a, b):
    return a + b


def sleepy(seconds):
    time.sleep(seconds)
    return "done"


def crash():
    os._exit(1)


def boom():
    raise ValueError("secret 9825012345 inside the worker")
