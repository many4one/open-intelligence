"""Record measured resources and explicit limits, never infer per-method peaks."""
import os
from common import OUT, load, write

def main():
    s = load(OUT/'resources-search.json'); server = load(OUT/'resources-server.json')
    imports = s['imports']
    def size(name):
        return imports[name]['stats']['_all']['primaries']['store']['size_in_bytes']
    write(OUT/'resources-summary.json',{'A0_import_seconds':imports['A0_import']['seconds'],
        'A1_coarse_import_seconds':imports['A1_coarse_import']['seconds'],
        'A1_fine_import_seconds':imports['A1_fine_import']['seconds'],
        'A0_index_bytes':size('A0_import'),'A1_index_bytes':size('A1_coarse_import')+size('A1_fine_import'),
        'client_cpu_seconds_cumulative':s['cpu_seconds'],'client_peak_rss_bytes_cumulative':s['peak_rss_bytes'],
        'server_memory_peak_bytes_cumulative':server.get('memory_peak_bytes'),
        'server_cpu_usage_usec_cumulative':server.get('cpu_usage_usec'),
        'isolated_per_method_ram_peak':None,'documents':s['documents'],'pdf_pages':s['pdf_pages'],
        'A0_passages':s['A0_passages'],'A1_passages':s['A1_passages'],'A1_coarse_regions':s['A1_coarse_regions'],
        'limitations':'Single cumulative run; A1 uses two indices. Unknown values are null; no performance advantage claimed.'})

if __name__ == '__main__':
    main()
