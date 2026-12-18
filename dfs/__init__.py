"""Distributed File Storage System (DFS).

A compact, educational distributed file storage system built on Python's
asyncio TCP stack.

Components:
    - NameNode: metadata leader storing the file -> chunk map.
    - DataNode: chunk storage server holding chunks on local disk.
    - Client:   streaming client that splits files into chunks, distributes
                them across DataNodes and reassembles them on read.
"""

__version__ = "1.0.0"
