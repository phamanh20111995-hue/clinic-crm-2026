// Danh muc tinh — cho form khach (+ Khach moi). Xa/phuong (3321) tach rieng (dataset lon).

// 54 dan toc Viet Nam
export const DAN_TOC = [
  'Kinh', 'Tày', 'Thái', 'Mường', 'Khmer', 'Hoa', 'Nùng', 'Mông', 'Dao', 'Gia Rai',
  'Ê Đê', 'Ba Na', 'Xơ Đăng', 'Sán Chay', 'Cơ Ho', 'Chăm', 'Sán Dìu', 'Hrê', 'Mnông', 'Ra Glai',
  'Xtiêng', 'Bru - Vân Kiều', 'Thổ', 'Khơ Mú', 'Cơ Tu', 'Giáy', 'Giẻ Triêng', 'Tà Ôi', 'Mạ', 'Co',
  'Chơ Ro', 'Xinh Mun', 'Hà Nhì', 'Chu Ru', 'Lào', 'Kháng', 'La Chí', 'Phù Lá', 'La Hủ', 'La Ha',
  'Pà Thẻn', 'Lự', 'Ngái', 'Chứt', 'Lô Lô', 'Mảng', 'Cơ Lao', 'Bố Y', 'Cống', 'Si La',
  'Pu Péo', 'Rơ Măm', 'Brâu', 'Ơ Đu',
]

// Quoc tich — full (Viet Nam + lang gieng/thong dung dau, roi A-Z)
export const QUOC_TICH = [
  'Việt Nam',
  // thong dung / lang gieng
  'Trung Quốc', 'Hàn Quốc', 'Nhật Bản', 'Đài Loan', 'Hồng Kông', 'Lào', 'Campuchia', 'Thái Lan',
  'Singapore', 'Malaysia', 'Indonesia', 'Philippines', 'Myanmar', 'Hoa Kỳ', 'Anh', 'Pháp', 'Đức', 'Nga',
  'Úc', 'Canada',
  // A-Z (con lai)
  'Afghanistan', 'Ai Cập', 'Albania', 'Algeria', 'Andorra', 'Angola', 'Argentina', 'Armenia', 'Áo',
  'Ả Rập Xê Út', 'Azerbaijan', 'Ấn Độ', 'Ba Lan', 'Bahamas', 'Bahrain', 'Bangladesh', 'Barbados',
  'Belarus', 'Bỉ', 'Belize', 'Benin', 'Bhutan', 'Bờ Biển Ngà', 'Bolivia', 'Bosnia và Herzegovina',
  'Botswana', 'Bồ Đào Nha', 'Brazil', 'Brunei', 'Bulgaria', 'Burkina Faso', 'Burundi', 'Cameroon',
  'Cape Verde', 'Chad', 'Chile', 'Colombia', 'Comoros', 'Congo', 'Costa Rica', 'Croatia', 'Cuba',
  'Cyprus (Síp)', 'CH Séc', 'Djibouti', 'Dominica', 'CH Dominica', 'Đan Mạch', 'Đông Timor', 'Ecuador',
  'El Salvador', 'Eritrea', 'Estonia', 'Eswatini', 'Ethiopia', 'Fiji', 'Gabon', 'Gambia', 'Georgia',
  'Ghana', 'Hà Lan', 'Haiti', 'Hàn Quốc (CHDCND Triều Tiên)', 'Honduras', 'Hungary', 'Hy Lạp', 'Iceland',
  'Iran', 'Iraq', 'Ireland', 'Israel', 'Jamaica', 'Jordan', 'Kazakhstan', 'Kenya', 'Kiribati', 'Kosovo',
  'Kuwait', 'Kyrgyzstan', 'Latvia', 'Lebanon (Li-băng)', 'Lesotho', 'Liberia', 'Libya', 'Liechtenstein',
  'Litva', 'Luxembourg', 'Madagascar', 'Malawi', 'Maldives', 'Mali', 'Malta', 'Maroc', 'Mauritania',
  'Mauritius', 'Mexico', 'Micronesia', 'Moldova', 'Monaco', 'Mông Cổ', 'Montenegro', 'Mozambique',
  'Na Uy', 'Nam Phi', 'Nam Sudan', 'Namibia', 'Nauru', 'Nepal', 'New Zealand', 'Nicaragua', 'Niger',
  'Nigeria', 'Oman', 'Pakistan', 'Palau', 'Palestine', 'Panama', 'Papua New Guinea', 'Paraguay', 'Peru',
  'Phần Lan', 'Qatar', 'Romania', 'Rwanda', 'Saint Kitts và Nevis', 'Saint Lucia',
  'Saint Vincent và Grenadines', 'Samoa', 'San Marino', 'Sao Tome và Principe', 'Senegal', 'Serbia',
  'Seychelles', 'Sierra Leone', 'Slovakia', 'Slovenia', 'Solomon', 'Somalia', 'Sri Lanka', 'Sudan',
  'Suriname', 'Syria', 'Tajikistan', 'Tanzania', 'Tây Ban Nha', 'Thổ Nhĩ Kỳ', 'Thụy Điển', 'Thụy Sĩ',
  'Togo', 'Tonga', 'Triều Tiên', 'Trinidad và Tobago', 'Tunisia', 'Turkmenistan', 'Tuvalu', 'Uganda',
  'Ukraina', 'Uruguay', 'UAE (Các TĐ Ả Rập)', 'Uzbekistan', 'Vanuatu', 'Vatican', 'Venezuela', 'Ý',
  'Yemen', 'Zambia', 'Zimbabwe',
  'Khác',
]

// 34 tinh/thanh sau sap nhap 2025 (6 TP + 28 tinh)
export const TINH_TP = [
  'Hà Nội', 'TP Hồ Chí Minh', 'Hải Phòng', 'Đà Nẵng', 'Cần Thơ', 'Huế',
  'Lai Châu', 'Điện Biên', 'Sơn La', 'Lạng Sơn', 'Cao Bằng', 'Quảng Ninh',
  'Tuyên Quang', 'Lào Cai', 'Thái Nguyên', 'Phú Thọ', 'Bắc Ninh', 'Hưng Yên',
  'Ninh Bình', 'Thanh Hóa', 'Nghệ An', 'Hà Tĩnh', 'Quảng Trị', 'Quảng Ngãi',
  'Gia Lai', 'Khánh Hòa', 'Lâm Đồng', 'Đắk Lắk', 'Đồng Nai', 'Tây Ninh',
  'Vĩnh Long', 'Đồng Tháp', 'An Giang', 'Cà Mau',
]
