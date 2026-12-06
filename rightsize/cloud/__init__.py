"""RightSize Cloud: the hosted, multi-tenant Deployment of the Proxy, with its Console API.

Cloud mode is on when the ``RIGHTSIZE_DATABASE`` environment variable is set; Self-hosted deployments never import
this package.
"""

from __future__ import annotations


def create_cloud_app(*args, **kwargs):
    """Build the RightSize Cloud FastAPI app (see ``rightsize.cloud.app.create_cloud_app``)."""
    from rightsize.cloud.app import create_cloud_app as build

    return build(*args, **kwargs)
