SELECT SearchPhrase FROM hits WHERE SearchPhrase <> '' ORDER BY EventTime, SearchPhrase FETCH FIRST 10 ROWS ONLY
