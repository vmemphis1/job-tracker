import os

# Never touch the real system keychain from tests; keys fall back to the test database.
os.environ["JOB_TRACKER_DISABLE_KEYRING"] = "1"
