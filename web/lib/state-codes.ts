/** LGD / Census state codes -> Atlas canonical state names (lib/states.ts). Boundary files are joined on this code, never on
 *  their own name field: the Survey of India state file (via NWDP) spells "Arunanchal Pradesh", "Andaman & Nicobar Island",
 *  "Dadra & Nagar Havelli and Daman & Diu". Codes checked 2026-11-26 against that file's `stcode` + `state` pairs. */
export const STATE_BY_LGD: Record<string, string> = {
  "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana",
  "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh",
  "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
  "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat", "27": "Maharashtra",
  "28": "Andhra Pradesh", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu",
  "34": "Puducherry", "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Ladakh",
  "38": "Dadra and Nagar Haveli and Daman and Diu",
};
