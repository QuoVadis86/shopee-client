import httpx

url = "https://seller.shopee.cn/api/cnsc/selleraccount/login/"

payload = {
  'password_hash': "0c018fe97f212b67356e6c921843567e",
  'remember': "true",
  'otp_type': "-1",
  'subaccount_phone': "8613107126910"
}

# headers = {
#   'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
#   'Accept': "application/json, text/plain, */*",
#   'Accept-Encoding': "gzip, deflate, br, zstd",
#   'Cookie': "SPC_F=jkEPKRDRiidCOglDbNUtUgCQvahHSMCk"
# }
cookies = {
  'SPC_F': 'jkEPKRDRiidCOglDbNUtUgCQvahHSMCk'
}

response = httpx.post(url, data=payload, cookies=cookies)

print(response.text)