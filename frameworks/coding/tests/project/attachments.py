class Attachments:
    def __init__(self, storage):
        self.storage = storage

    def save_invoice(self, customer_id, file_name, data):
        key = f"invoices/{customer_id}/{file_name}"
        return self.storage.upload(key, data)

    def save_contract(self, customer_id, file_name, data):
        key = f"contracts/{customer_id}/{file_name}"
        return self.storage.upload(key, data)
