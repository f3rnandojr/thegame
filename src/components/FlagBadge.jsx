const CODE_MAP = {
  BRA: 'br', ARG: 'ar', ESP: 'es', POR: 'pt',
  ENG: 'gb-eng', GER: 'de', FRA: 'fr', ITA: 'it',
  URU: 'uy', COL: 'co', VEN: 've', PAR: 'py',
  ECU: 'ec', PER: 'pe', CHI: 'cl', USA: 'us',
  JPN: 'jp', KOR: 'kr', SEN: 'sn', NGA: 'ng',
  MAR: 'ma', GHA: 'gh', CRO: 'hr', SRB: 'rs',
  DEN: 'dk', SWE: 'se', NOR: 'no', SUI: 'ch',
  AUT: 'at', POL: 'pl', UKR: 'ua', TUR: 'tr',
  SCO: 'gb-sct', WAL: 'gb-wls', IRL: 'ie', NED: 'nl',
  BEL: 'be', SVK: 'sk', SVN: 'si', SLO: 'si',
  GRE: 'gr', MLT: 'mt', CUW: 'cw',
  BRAZIL: 'br', BRASIL: 'br', ARGENTINA: 'ar', SPAIN: 'es',
  ESPANHA: 'es', PORTUGAL: 'pt', ENGLAND: 'gb-eng',
  INGLATERRA: 'gb-eng', GERMANY: 'de', ALEMANHA: 'de',
  FRANCE: 'fr', FRANCA: 'fr', ITALY: 'it', ITALIA: 'it',
  URUGUAY: 'uy', COLOMBIA: 'co', VENEZUELA: 've',
  PARAGUAY: 'py', PARAGUAI: 'py', ECUADOR: 'ec', PERU: 'pe',
  CHILE: 'cl', UNITEDSTATES: 'us', JAPAN: 'jp',
  JAPAO: 'jp', SOUTHAFRICA: 'za', BELGIUM: 'be', BELGICA: 'be',
  AUSTRIA: 'at', UKRAINE: 'ua', UCRANIA: 'ua', TURKEY: 'tr',
  TURQUIA: 'tr', MOROCCO: 'ma', MARROCOS: 'ma',
  NIGERIA: 'ng', NORWAY: 'no', NORUEGA: 'no', POLAND: 'pl',
  POLONIA: 'pl', SWEDEN: 'se', SUECIA: 'se', HOLLAND: 'nl',
  HOLANDA: 'nl', NETHERLANDS: 'nl', PAISESBAIXOS: 'nl',
  SLOVAKIA: 'sk', ESLOVAQUIA: 'sk', SLOVENIA: 'si',
  ESLOVENIA: 'si',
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
