import httpx
import json

url = "https://seller.shopee.cn/api/v4/accounting/cbpc/seller_income/income_statement/get_generatable_income_statements"

payload = {
  "statement_type": "fixed_date",
  "start_time": 1751299200,
  "end_time": 1778947199,
  "pagination_info": {
    "cursor": "eyJQYXlvdXRJRCI6MCwiQ3RpbWUiOjB9Cg==",
    # "cursor": "eyJQYXlvdXRJRCI6NjkxNzgxMjQyODI1NTU1NTEyOCwiQ3RpbWUiOjE3NjYzNDIzMjl9Cg==",
    "limit": 2,
    "direction": 0
  }
}

headers = {
  'Accept': "application/json, text/plain, */*",
  'Accept-Encoding': "gzip, deflate, br, zstd",
  'Content-Type': "application/json",
  'Cookie': "_ga=GA1.1.1093400632.1768398387; _ga_N181PS3K9C=GS2.1.s1768398386$o1$g1$t1768398391$j55$l0$h531995136; REC_T_ID=754011f3-f14f-11f0-9dda-421c3a0332d1; SPC_R_T_ID=PhJM/hsvQ4jXsVBNfIP+myeXwPlHhjV2B2Fhbdv5V0eluO5IPDmJ9VbUPSQTk3UZP7lh19dJ5JqHn+E4CvhmBhFnVATUJcu4/OLy6G6lBN0yVNZYTl9yNsedvKZ0ug8txzTeADUMYz8vsbq+5Sxz0ryNHNVdBcJ0EYv15/h1pX0=; SPC_R_T_IV=bzhkZkw5WDVzSjJGZ1RWcw==; SPC_T_ID=PhJM/hsvQ4jXsVBNfIP+myeXwPlHhjV2B2Fhbdv5V0eluO5IPDmJ9VbUPSQTk3UZP7lh19dJ5JqHn+E4CvhmBhFnVATUJcu4/OLy6G6lBN0yVNZYTl9yNsedvKZ0ug8txzTeADUMYz8vsbq+5Sxz0ryNHNVdBcJ0EYv15/h1pX0=; SPC_T_IV=bzhkZkw5WDVzSjJGZ1RWcw==; _QPWSDCXHZQA=76689173-08b1-41e8-8fce-3aeaf755dd25; REC7iLP4Q=57f14696-6d02-452e-b96f-e8655fc58834; SC_DFP=wiXUIYYcMNDVBOjkuzeRqywCzyYFZPJG; ca_gen_id=80542879; SPC_CDS=4470a660-decc-45ac-a918-6a4977472f48; SPC_SI=RIcFagAAAABQT2NSZWpaYlOyBQAAAAAAS2N1N0pnbFI=; SPC_CDS_CHAT=1faaf8d4-3ff4-4d35-8b19-218e0cf6a00c; _sapid=a147663811d90151a41aaa3a1a72dbe3393d2add379f8ddac21bb9fa; fulfillment-language=zh-CN; SPC_F=fYkWpSpYkcYTpsZFsEyXbVmPxOmFtuOq; CNSC_SSO=dzRn9jcay1Iz0hUsjAm8wwOYAcAdd0pk8LdTYzbC1eYOpEm6c79wa+TFSdKedNZ2; SPC_CNSC_SESSION=18794f7684889adce0eb4254527160e8_2_4085439_gMDp0Ee7lYWjm3YznC1BD2UtVl+N2G3Ex9MJD5ojan42IZzntRxWJqr7ct1RBHwDIBUpbJYbVLItWUxd9tjJ9vC9C/wuicJW5X9+kfgKvgEW6Y2SLjscmsant8n3dCrxEGQSHP8pwzc/4bq/Qj8+nHJOsdf5bvqcnF31PHTJIjIx3XWkmmasxmug3PRm4uQcDuCjgULz+md2uwtpPs0wkxSQrow16M0XKP3IH79aHb2Nt0qlbcHZY8g1qZV1qGf4G; SPC_SC_OFFLINE_TOKEN=eyJkYXRhIjoidHQ5V3RYOHJDNU1JRU1jYWNWVjByZjN0cG1RR1F2TGZNVDdkdDdoYnZxT1VkV3ZyNjR1TGRQdldUYW8yZFRNN1VEWUlxRUJiekwyV0FsVldXbmlPaWQ3VmY2Q0RodXdEUm9Yd0JucDFsVzJ5cUpzVDhpeTlOZkt0RXQ1SmwxN25xNWFTTEk5bEZPMEFPZHVFS210OG1PNXZ6Q3FZL3hDVnNFOGxmcG91VkUxNjVZbVpzR2R1MmlzT0xCRzRBb3F4TjFiL0VUeVBqR1VwZGUrK0dkNDhoQT09IiwiaXYiOiI1TXdUUkdFQTBkWkFoNExZTlV2T05BPT0iLCJzaWduIjoiYUdHaER4bXIvYytBRzAvb2d2UXBWUW43YXFma3V6UzJGYnJxSzV0YnBjR1d6NDhlY0g5RzdTSnlyZ2lwR29lamRzNEMydjNiUks2U2FINVpyL00wQ3c9PSJ9; shopee_webUnique_ccd=an9C5Z4F1ch%2Fsqayy52tNA%3D%3D%7CkdNBl0W5%2FUhZpu5HxKL1bUIBzYe00Lh05DRdmLfceHCFlwcySqDljTgp697Q%2BhjCYgD4CX0%2FMSppKg%3D%3D%7C7rUnldsxnQ7BuO%2FH%7C08%7C3; ds=0873befb1e2fcef66187f6bb1fce154a; SPC_SEC_SI=v1-UU05TnJNajFqRmRWWTZyZ68hcUikfZJQG8hdgUn47WCbPXvej1eGAFvRuVd7r5icrkwpE1KnTSudoUJ+3GoNz9VYyVmHKgc5s+rKyNSKqko="
}

response = httpx.post(url, json=payload, headers=headers)

print(response.text)