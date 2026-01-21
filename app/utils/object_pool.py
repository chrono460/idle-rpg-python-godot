from typing import List, TypeVar, Generic, Optional

T = TypeVar("T")

class ObjectPool(Generic[T]):
    """
    A generic object pool for reusing objects to reduce GC pressure.
    """
    def __init__(self, factory, reset_fn=None, max_size=1000):
        self._factory = factory
        self._reset_fn = reset_fn
        self._max_size = max_size
        self._pool: List[T] = []

    def get(self, **kwargs) -> T:
        """
        Retrieves an object from the pool or creates a new one.
        kwargs are passed to factory or used to re-initialize if needed.
        """
        if self._pool:
            obj = self._pool.pop()
            if self._reset_fn:
                self._reset_fn(obj, **kwargs)
            return obj
        return self._factory(**kwargs)

    def release(self, obj: T):
        """
        Returns an object to the pool.
        """
        if len(self._pool) < self._max_size:
            self._pool.append(obj)
