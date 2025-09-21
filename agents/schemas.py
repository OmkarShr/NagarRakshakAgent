from pydantic import BaseModel, Field, validator
from typing import Optional, List
import re

class FIRSchema(BaseModel):
    """Pydantic model for validating FIR data."""
    victim_full_name: Optional[str] = Field(None, description="The full name of the victim.")
    contact_phone: Optional[str] = Field(None, description="The contact phone number of the victim (Indian format).")
    contact_email: Optional[str] = Field(None, description="The contact email of the victim.")
    
    incident_type: Optional[str] = Field(None, description="The type of incident (e.g., theft, assault).")
    incident_datetime: Optional[str] = Field(None, description="The date and time of the incident (YYYY-MM-DD HH:MM).")
    incident_location_address: Optional[str] = Field(None, description="The location of the incident.")
    incident_description: Optional[str] = Field(None, description="A detailed narrative of the incident.")
    
    suspect_names: Optional[str] = Field(None, description="A list of suspect names, if any.")
    witness_names_contacts: Optional[str] = Field(None, description="Names and contacts of any witnesses.")
    property_details: Optional[str] = Field(None, description="Details of any property involved (e.g., IMEI, vehicle number).")
    attachments: Optional[List[str]] = Field(None, description="A list of file paths for any attachments.")

    # System-assigned fields
    fir_number: Optional[str] = Field(None, description="The unique FIR number assigned by the system.")
    created_at: Optional[str] = Field(None, description="The timestamp when the FIR was created.")

    @validator('contact_phone')
    def validate_indian_phone_number(cls, v):
        """Validate that the phone number is a valid Indian mobile number."""
        # FIX: Only validate if the value is not None or empty.
        if v and not re.match(r'^(\+91[\-\s]?)?[789]\d{9}$', v):
            raise ValueError('Invalid Indian phone number format. It should be 10 digits starting with 7, 8, or 9.')
        return v