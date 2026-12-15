from typing import Annotated

from fastapi import Depends, Request

from src.gateway.service.gateway import GatewayService


def get_service(request: Request) -> GatewayService:
    service: GatewayService = request.app.state.service
    return service


ServiceDep = Annotated[GatewayService, Depends(get_service)]
