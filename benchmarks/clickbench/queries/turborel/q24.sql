SELECT SearchPhrase FROM hits WHERE SearchPhrase <> '' ORDER BY EventTime FETCH FIRST 10 ROWS ONLY
