// Cobre todo nationality/nationality_code hoje no banco (incl. grafias em
// portugues e ingles do mesmo pais) -- ver analise em src/components/FlagBadge.jsx.
const CODE_MAP = {
  // codigos curtos (nationality_code)
  BR: 'br', BRA: 'br', ARG: 'ar', ESP: 'es', POR: 'pt',
  ENG: 'gb-eng', GER: 'de', FRA: 'fr', ITA: 'it',
  URU: 'uy', COL: 'co', VEN: 've', PAR: 'py',
  ECU: 'ec', PER: 'pe', CHI: 'cl', USA: 'us',
  JPN: 'jp', KOR: 'kr', SEN: 'sn', NGA: 'ng',
  MAR: 'ma', GHA: 'gh', CRO: 'hr', SRB: 'rs',
  DEN: 'dk', SWE: 'se', NOR: 'no', SUI: 'ch',
  AUT: 'at', POL: 'pl', UKR: 'ua', TUR: 'tr',
  SCO: 'gb-sct', WAL: 'gb-wls', IRL: 'ie', NED: 'nl',
  BEL: 'be', SVK: 'sk', SVN: 'si', SLO: 'si',
  GRE: 'gr', MLT: 'mt', CUW: 'cw', KAZ: 'kz', RUS: 'ru',

  // nomes por extenso (ingles e portugues), normalizados sem acento/espaco
  BRAZIL: 'br', BRASIL: 'br', ARGENTINA: 'ar', SPAIN: 'es',
  ESPANHA: 'es', PORTUGAL: 'pt', ENGLAND: 'gb-eng',
  INGLATERRA: 'gb-eng', GERMANY: 'de', ALEMANHA: 'de',
  FRANCE: 'fr', FRANCA: 'fr', ITALY: 'it', ITALIA: 'it',
  URUGUAY: 'uy', URUGUAI: 'uy', COLOMBIA: 'co',
  VENEZUELA: 've', PARAGUAY: 'py', PARAGUAI: 'py',
  ECUADOR: 'ec', EQUADOR: 'ec', PERU: 'pe',
  CHILE: 'cl', UNITEDSTATES: 'us', JAPAN: 'jp',
  JAPAO: 'jp', SOUTHAFRICA: 'za', BELGIUM: 'be', BELGICA: 'be',
  AUSTRIA: 'at', UKRAINE: 'ua', UCRANIA: 'ua', TURKEY: 'tr',
  TURKIYE: 'tr', TURQUIA: 'tr', MOROCCO: 'ma', MARROCOS: 'ma',
  NIGERIA: 'ng', NORWAY: 'no', NORUEGA: 'no', POLAND: 'pl',
  POLONIA: 'pl', SWEDEN: 'se', SUECIA: 'se', HOLLAND: 'nl',
  HOLANDA: 'nl', NETHERLANDS: 'nl', PAISESBAIXOS: 'nl',
  SLOVAKIA: 'sk', ESLOVAQUIA: 'sk', SLOVENIA: 'si',
  ESLOVENIA: 'si', DENMARK: 'dk', GHANA: 'gh', SENEGAL: 'sn',
  IRELAND: 'ie', SCOTLAND: 'gb-sct', WALES: 'gb-wls',
  NORTHERNIRELAND: 'gb-nir', CROATIA: 'hr', SERBIA: 'rs',
  RUSSIA: 'ru', KAZAKHSTAN: 'kz', CAZAQUISTAO: 'kz',

  ALBANIA: 'al', ALGERIA: 'dz', ANGOLA: 'ao', ARMENIA: 'am',
  AUSTRALIA: 'au', BOSNIAHERZEGOVINA: 'ba', BULGARIA: 'bg',
  BURKINAFASO: 'bf', BURUNDI: 'bi', CAMEROON: 'cm', CANADA: 'ca',
  CAPEVERDE: 'cv', CENTRALAFRICANREPUBLIC: 'cf', COMOROS: 'km',
  CONGO: 'cg', COTEDIVOIRE: 'ci', CYPRUS: 'cy',
  CZECHREPUBLIC: 'cz', DRCONGO: 'cd', DOMINICANREPUBLIC: 'do',
  EGYPT: 'eg', EQUATORIALGUINEA: 'gq', ESTONIA: 'ee',
  FINLAND: 'fi', FRENCHGUIANA: 'gf', GABON: 'ga', GEORGIA: 'ge',
  GREECE: 'gr', GUADELOUPE: 'gp', GUINEA: 'gn',
  GUINEABISSAU: 'gw', HAITI: 'ht', HONDURAS: 'hn',
  HUNGARY: 'hu', ICELAND: 'is', INDONESIA: 'id', IRAQ: 'iq',
  ISRAEL: 'il', JAMAICA: 'jm', JORDAN: 'jo', KENYA: 'ke',
  KOREASOUTH: 'kr', KOSOVO: 'xk', LATVIA: 'lv', LIBYA: 'ly',
  LITHUANIA: 'lt', LUXEMBOURG: 'lu', MALAYSIA: 'my', MALI: 'ml',
  MAURITANIA: 'mr', MEXICO: 'mx', MOLDOVA: 'md',
  MONTENEGRO: 'me', MOZAMBIQUE: 'mz', NEWZEALAND: 'nz',
  NIGER: 'ne', NORTHMACEDONIA: 'mk', PANAMA: 'pa',
  ROMANIA: 'ro', SAUDIARABIA: 'sa', SIERRALEONE: 'sl',
  SURINAME: 'sr', SWITZERLAND: 'ch', SYRIA: 'sy',
  THAILAND: 'th', THEGAMBIA: 'gm', TOGO: 'tg',
  TRINIDADANDTOBAGO: 'tt', TUNISIA: 'tn', UZBEKISTAN: 'uz',
  ZAMBIA: 'zm', ZIMBABWE: 'zw',
}

function normalize(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-zA-Z]/g, '')
    .toUpperCase()
}

export default function FlagBadge({ code, nationality }) {
  const raw = code || nationality
  if (!raw) return null
  const key = normalize(raw)
  const iso = CODE_MAP[key]
  if (!iso) return null
  return (
    <span style={{
      width: 20, height: 20, borderRadius: '50%', overflow: 'hidden',
      display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
      border: '1px solid rgba(255,255,255,0.1)', flexShrink: 0,
    }}>
      <img
        src={`https://flagcdn.com/w20/${iso}.png`}
        alt={code}
        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
      />
    </span>
  )
}
