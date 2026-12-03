import sqlite3
import unittest
from unittest.mock import patch

from benchmark import benchmark


class BenchmarkTests(unittest.TestCase):
    def test_connection_closed(self):
        connect = sqlite3.connect
        connections = []

        def track(*args, **kwargs):
            db = connect(*args, **kwargs)
            connections.append(db)
            return db

        with patch('benchmark.sqlite3.connect', side_effect=track):
            result = benchmark()
        self.assertTrue(result['identical_results'])
        self.assertEqual(result['rows_in_table'], 100000)
        self.assertEqual(len(connections), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            connections[0].execute('SELECT 1')
