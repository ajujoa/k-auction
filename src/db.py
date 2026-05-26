"""
MariaDB 연결 관리 모듈.
"""

import pymysql
import configparser
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class Database:
    """MariaDB 연결 관리."""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            config_path = str(Path(__file__).parent.parent / "config" / "settings.ini")

        config = configparser.ConfigParser()
        config.read(config_path, encoding="utf-8")

        db_config = config["database"]
        self.host = db_config.get("host", "localhost")
        self.port = int(db_config.get("port", 3306))
        self.user = db_config.get("user", "root")
        self.password = db_config.get("password", "")
        self.database = db_config.get("database", "k_auction")
        self.charset = db_config.get("charset", "utf8mb4")

        self.conn: Optional[pymysql.Connection] = None

    def connect(self) -> pymysql.Connection:
        if self.conn is None or not self.conn.open:
            self.conn = pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                charset=self.charset,
                cursorclass=pymysql.cursors.DictCursor,
            )
            logger.info(f"DB 연결: {self.host}:{self.port}/{self.database}")
        return self.conn

    def close(self):
        if self.conn and self.conn.open:
            self.conn.close()
            logger.info("DB 연결 종료")

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.close()
