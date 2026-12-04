SELECT UserID, SearchPhrase, COUNT(*) AS sqlscan_c3 FROM hits GROUP BY UserID, SearchPhrase ORDER BY UserID, SearchPhrase, sqlscan_c3 LIMIT 10
