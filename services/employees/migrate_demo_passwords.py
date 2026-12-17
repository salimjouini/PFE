"""Explicitly convert the original three plaintext test passwords, once."""
from .db import connect
from .security import hash_password

def main():
    accounts={"employee1":"pass123","employee2":"pass456","employee3":"pass789"}
    with connect() as conn:
        with conn.cursor() as cur:
            converted=0
            for username,password in accounts.items():
                cur.execute("UPDATE public.employee SET password = %s WHERE username = %s AND password = %s",
                            (hash_password(password),username,password))
                converted+=cur.rowcount
    print(f"Converted {converted} demo password(s). Already hashed or changed passwords were not modified.")

if __name__=="__main__":
    main()
