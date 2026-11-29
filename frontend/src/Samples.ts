// Sample chips built from configured site names; s1/s2 fall back when fewer sites exist.
export function buildSamples(sites: string[]): { lang: string; text: string }[] {
  const s1 = sites[0] ?? 'Site 1'
  const s2 = sites[1] ?? 'Site 2'
  const unknown = 'Zone Z9'
  return [
    { lang: 'EN', text: `10 bags of cement received at ${s1}` },
    { lang: 'HI', text: 'आज साइट पर 10 बोरी सीमेंट आया ' + s1 + ' पर' },
    { lang: 'BN', text: 'আজ ' + s1 + ' সাইটে ১০ বস্তা সিমেন্ট এসেছে' },
    { lang: 'BN', text: s2 + ' তে ১০ বস্তা সিমেন্ট এসেছে' },
    { lang: 'HI', text: s2 + ' पर 20 बोरी सीमेंट आया' },
    { lang: 'EN', text: `500 kg of steel received at ${s2}` },
    { lang: 'EN', text: `5 bags of cement received at ${unknown}` },
    { lang: 'EN', text: 'We need 15 bags of cement for tomorrow' },
    { lang: 'EN', text: 'How much cement is in stock?' },
    { lang: 'EN', text: `check me in at ${s1}` },
    { lang: 'EN', text: `check me out of ${s1}` },
    { lang: 'EN', text: `slab work at ${s1} is 60 percent done` },
    { lang: 'EN', text: `what is the status at ${s1}` },
    ...(sites.length >= 2 ? [{ lang: 'EN', text: `move 5 bags of cement from ${s1} to ${s2}` }] : []),
  ]
}
