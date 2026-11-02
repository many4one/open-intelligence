"""Run B only after a proved API-compatibility correction; never repeat A/C."""
import json
from pathlib import Path
from common import write,sha
from run import execute,OUT,ROOT
from worker import request

def main():
    original={'processors':[{'attachment':{'field':'data','indexed_chars':-1,'remove_binary':True}}]}
    try:
        request('PUT','/_ingest/pipeline/e7a-original-compatibility-probe',original)
        raise AssertionError('Original parameter unexpectedly supported: stop diagnosis')
    except ValueError as error:
        reason=str(error)
        assert 'remove_binary' in reason and 'support' in reason,reason
    # This function is executed in the tools container, with only B runtime network.
    write('/output/compact/B-compatibility.json',{'original_pipeline':original,'error':reason,
          'correction':'Separate remove processor; same attachment field and indexed_chars=-1',
          'gold_queries_or_parameters_used':False})
    print(reason)

if __name__=='__main__':main()
