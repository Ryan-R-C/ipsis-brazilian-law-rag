"""The API routes, one `APIRouter` per endpoint, built over the shared `ApiContext`.

Each route passes its OpenAPI operation ID and summary explicitly: FastAPI would derive them from
the function's name, and they are part of the published schema (the frontend's generated types
name the operations). The description comes from the docstring (user decision, 11/12/2026: the
OpenAPI descriptions are developer documentation and follow the code into English).
"""
