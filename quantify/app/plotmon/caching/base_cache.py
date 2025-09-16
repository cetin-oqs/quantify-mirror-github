from abc import ABC


class BaseCache(ABC):
    """
    Abstract class to cache data with id and retrieve it later.
    Future implementations could use in memory and redis based caching.
    """

    def set(self, cache_id: str, data: dict):
        """
        Store data in the cache with the given id.

        Parameters
        ----------
        cache_id : str
            The identifier for the cached data.
        data : dict
            The data to be cached.

        """
        raise NotImplementedError

    def get(self, cache_id: str) -> dict | None:
        """
        Retrieve data from the cache using the given id.

        Parameters
        ----------
        cache_id : str
            The identifier for the cached data.

        Returns
        -------
        dict | None
            The cached data if found, otherwise None.

        """
        raise NotImplementedError
