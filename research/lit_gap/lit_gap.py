"""Parameter gap analysis of the airborne-microplastic literature (Europe PMC REST API).

Usage: python3 research/lit_gap/lit_gap.py  → gap_counts.json
Corpus: 'microplastic*' in title/abstract + air/atmosphere terms. Counts are term matches (upper bounds);
the ratio to the whole microplastic corpus shows gaps that are 'studied in other media but not in air'.
"""
import json, urllib.request, urllib.parse, time, csv
CORE='(TITLE:microplastic* OR ABSTRACT:microplastic*) AND (TITLE:(airborne OR atmospheric OR atmosphere OR "air") OR ABSTRACT:("airborne" OR "atmospheric deposition" OR "suspended atmospheric" OR "atmospheric microplastic*" OR "air samples"))'
def epmc(q, n=1):
    u='https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+urllib.parse.urlencode({'query':q,'format':'json','pageSize':n,'resultType':'lite','sort':'CITED desc'})
    for _ in range(4):
        try: return json.load(urllib.request.urlopen(u,timeout=60))
        except Exception: time.sleep(3)
    raise RuntimeError(q)
def ta(expr): return f'(TITLE:({expr}) OR ABSTRACT:({expr}))'
P=[ # (group, parameter, query)
 ('core','Wind','wind'),('core','Precipitation','rain OR rainfall OR precipitation'),('core','Temperature','temperature'),
 ('core','Traffic / roads','traffic OR "tire wear" OR "tyre wear" OR road'),('core','Population / human activity','population OR "human activit*"'),
 ('meteo','Boundary layer / mixing height','"boundary layer" OR "mixing height" OR "mixing layer"'),
 ('meteo','Relative humidity','humidity'),('meteo','UV / solar radiation / photo-ageing','ultraviolet OR "UV radiation" OR "solar radiation" OR photodegradation OR "photo-oxidation" OR photoaging'),
 ('meteo','Electrostatic charge','electrostatic OR triboelectric OR "electric charge" OR "electric field"'),
 ('meteo','Atmospheric stability / inversion','"atmospheric stability" OR "temperature inversion" OR "stable boundary layer" OR inversion'),
 ('meteo','Turbulence / gusts','turbulence OR gust OR gusts'),('meteo','Fog / dew','fog OR dew'),
 ('meteo','Antecedent dry period','"antecedent dry" OR "dry period" OR "dry days" OR "dry spell"'),
 ('meteo','Desert dust transport','"Saharan" OR "desert dust" OR "dust storm" OR "dust event"'),
 ('traffic','Vehicle speed / braking / acceleration','"vehicle speed" OR braking OR deceleration OR acceleration OR "stop-and-go"'),
 ('traffic','Electric vehicles / vehicle mass','"electric vehicle" OR "electric vehicles" OR "vehicle weight" OR "vehicle mass"'),
 ('traffic','Heavy-vehicle share','"heavy-duty" OR "heavy vehicle" OR "heavy vehicles" OR truck OR trucks'),
 ('traffic','Road dust / road-surface load','"road dust" OR "street dust" OR "road surface"'),
 ('traffic','Street sweeping / road cleaning','"street sweeping" OR "road cleaning" OR "street cleaning" OR "road sweeping"'),
 ('traffic','Road-marking paint','"road marking" OR "road markings" OR "road paint"'),
 ('source','Pedestrian movement / foot traffic','pedestrian OR pedestrians OR footfall OR "foot traffic"'),
 ('source','Laundry dryer exhaust','dryer OR dryers OR "tumble dryer"'),
 ('source','Ventilation / indoor–outdoor exchange','ventilation OR HVAC OR "indoor-outdoor" OR "indoor/outdoor"'),
 ('source','Construction / demolition','construction OR demolition'),
 ('source','Artificial turf / rubber granules','"artificial turf" OR "synthetic turf" OR "crumb rubber" OR "artificial grass"'),
 ('source','Landscaping: mowing / trimmer line','"string trimmer" OR "grass trimmer" OR mowing OR "lawn mower" OR "trimmer line"'),
 ('source','Litter / environmental waste','litter OR "waste bin" OR "waste bins" OR "mismanaged plastic"'),
 ('source','Sea spray','"sea spray" OR "sea-to-air" OR "sea surface microlayer" OR "ocean emission"'),
 ('source','Aerosolisation from freshwater surfaces','("bubble burst" OR "bubble bursting" OR aerosolization) AND (lake OR river OR freshwater OR pond)'),
 ('space','Urban morphology / street canyon','"street canyon" OR "urban morphology" OR "building density" OR "sky view factor" OR "building height"'),
 ('space','Vegetation / leaf area index','"leaf area index" OR "tree canopy" OR "vegetation cover" OR "green space" OR "green spaces"'),
 ('space','Resuspension','resuspension OR re-suspension OR resuspended'),
 ('space','Topography / elevation','topography OR elevation OR altitude OR terrain'),
 ('method','High temporal resolution / diurnal cycle','diurnal OR hourly OR "high temporal resolution" OR "high-resolution temporal"'),
 ('method','Real-time / automated measurement','"real-time" OR "online monitoring" OR "automated detection" OR "continuous monitoring"'),
 ('method','Dispersion / transport model','"dispersion model" OR "transport model" OR HYSPLIT OR "Lagrangian" OR "chemical transport model"'),
 ('method','Digital twin','"digital twin"'),
 ('method','Machine learning','"machine learning" OR "deep learning" OR "random forest"'),
 ('method','Pollen / bioaerosol confusion','pollen OR bioaerosol OR bioaerosols'),
]
import json, time
ALL='(TITLE:microplastic* OR ABSTRACT:microplastic*)'
REFINE={
 'Vegetation / leaf area index':'leaf OR leaves OR foliar OR tree OR trees OR vegetation OR canopy',
 'Urban morphology / street canyon':'"street canyon" OR "urban morphology" OR "building density" OR "sky view" OR "urban form" OR "urban canyon"',
 'Pedestrian movement / foot traffic':'pedestrian OR pedestrians OR footfall OR "foot traffic" OR walking OR trampling',
 'Aerosolisation from freshwater surfaces':'"bubble burst" OR "bubble bursting" OR "lake spray" OR "freshwater aerosol" OR "water-to-air" OR "water to air"',
 'Landscaping: mowing / trimmer line':'"string trimmer" OR "grass trimmer" OR mowing OR "lawn mower" OR "trimmer line" OR "brush cutter" OR landscaping',
 'Artificial turf / rubber granules':'"artificial turf" OR "synthetic turf" OR "crumb rubber" OR "artificial grass" OR "rubber granule" OR "infill"',
}
P2=[(g,n,REFINE.get(n,e)) for g,n,e in P]
all_n=epmc(ALL)['hitCount']; core_n=epmc(CORE)['hitCount']
rows=[]
for g,name,expr in P2:
    ra=epmc(f'{CORE} AND {ta(expr)}', n=5); time.sleep(0.35)
    rall=epmc(f'{ALL} AND {ta(expr)}'); time.sleep(0.35)
    top=[{'title':x.get('title',''),'doi':x.get('doi'),'year':x.get('pubYear'),'journal':x.get('journalTitle'),'cited':x.get('citedByCount')} for x in ra.get('resultList',{}).get('result',[])]
    rows.append({'group':g,'parameter':name,'query':expr,'air_corpus_n':ra['hitCount'],'air_corpus_pct':round(100*ra['hitCount']/core_n,2),
                 'all_mp_n':rall['hitCount'],'all_mp_pct':round(100*rall['hitCount']/all_n,2),'top':top})
json.dump({'core_n':core_n,'all_n':all_n,'rows':rows,'core_query':CORE,'all_query':ALL,'date':time.strftime('%Y-%m-%d'),'source':'Europe PMC REST API'},open('gap_counts.json','w'),ensure_ascii=False,indent=1)
print('air corpus',core_n,'| whole MP corpus',all_n)
for r in sorted(rows,key=lambda r:r['air_corpus_pct']):
    ratio = (r['all_mp_pct']/r['air_corpus_pct']) if r['air_corpus_pct'] else float('inf')
    print(f"air {r['air_corpus_n']:4d} ({r['air_corpus_pct']:5.2f}%) | all MP {r['all_mp_n']:5d} ({r['all_mp_pct']:5.2f}%) | ratio {ratio:5.1f} | [{r['group']}] {r['parameter']}")
