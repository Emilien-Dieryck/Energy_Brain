"""
Role-Based Access Control (RBAC) pour protéger les endpoints sensibles.
Le user SYSTEM ne peut que s'authentifier et connecter l'agent (WebSocket).
Il ne peut RIEN faire d'autre (pas de data access, pas de device control).
"""
import logging
from functools import wraps
from fastapi import HTTPException, status, Depends
from app.security.auth import get_current_user
from app.models.user import UserRole

logger = logging.getLogger("app.rbac")


def require_role(*required_roles: UserRole):
    """
    Décorateur qui vérifie le rôle de l'utilisateur actuel.
    
    Utilisation:
        @require_role(UserRole.NORMAL)
        def get_user_data(current_user=Depends(get_current_user)):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, current_user=None, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            if current_user.role not in [r.value for r in required_roles]:
                logger.warning(
                    f"Access denied: user_id={current_user.id} email={current_user.email} "
                    f"role={current_user.role} required={[r.value for r in required_roles]}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"User role '{current_user.role}' not authorized for this action. "
                           f"Required: {', '.join([r.value for r in required_roles])}"
                )
            
            return await func(*args, current_user=current_user, **kwargs)
        
        @wraps(func)
        def sync_wrapper(*args, current_user=None, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            if current_user.role not in [r.value for r in required_roles]:
                logger.warning(
                    f"Access denied: user_id={current_user.id} email={current_user.email} "
                    f"role={current_user.role} required={[r.value for r in required_roles]}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"User role '{current_user.role}' not authorized for this action. "
                           f"Required: {', '.join([r.value for r in required_roles])}"
                )
            
            return func(*args, current_user=current_user, **kwargs)
        
        # Retourne async ou sync selon qu'il y a await
        if hasattr(func, '__code__') and 'await' in func.__code__.co_names:
            return async_wrapper
        return sync_wrapper
    
    return decorator


async def get_normal_user(current_user=Depends(get_current_user)):
    """
    Dependency qui vérifie que l'utilisateur est NORMAL (pas SYSTEM).
    Utilisation:
        @router.post("/devices")
        def create_device(..., current_user=Depends(get_normal_user)):
            ...
    """
    if current_user.role == UserRole.SYSTEM.value:
        logger.warning(
            f"System user blocked from action: user_id={current_user.id} email={current_user.email}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System users are not authorized to perform this action"
        )
    return current_user
