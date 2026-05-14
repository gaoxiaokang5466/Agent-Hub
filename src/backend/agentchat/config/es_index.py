class ESIndex:
    index_delete = """{{
        "query": {{
            "term": {{
                "file_id": "{file_id}"
            }}
        }}
    }}"""

    index_search_content = """{{
      "size": 10,
      "timeout": "3s",
      "query": {{
        "match": {{
          "content": {{
            "query": "{query}",
            "operator": "or",
            "minimum_should_match": "60%",
            "boost": 2.0
          }}
        }}
      }}
    }}"""

    index_search_summary = """{{
          "size": 10,
          "timeout": "3s",
          "query": {{
            "match": {{
              "summary": {{
                "query": "{query}",
                "operator": "or",
                "minimum_should_match": "60%",
                "boost": 2.0
              }}
            }}
          }}
        }}"""

    index_config = """{
      "settings": {},
      "mappings": {
        "properties": {
          "chunk_id": {
            "type": "keyword"
          },
          "content": {
            "type": "text"
          },
          "summary": {
            "type": "text"
          },
          "file_id": {
            "type": "keyword"
          },
          "knowledge_id": {
            "type": "keyword"
          },
          "file_name": {
            "type": "keyword"
          },
          "update_time": {
            "type": "date",
            "format": "strict_date_optional_time||epoch_millis"
          },
          "chunk_index": {
            "type": "integer"
          },
          "char_count": {
            "type": "integer"
          }
        }
      }
    }"""
