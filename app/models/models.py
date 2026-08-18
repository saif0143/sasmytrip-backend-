import enum
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Enum, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship

from app.database import Base


class UserRole(str, enum.Enum):
    CUSTOMER = "customer"        # regular traveller / end user
    AGENT = "agent"               # travel agent — manages bookings on behalf of customers
    DISTRIBUTOR = "distributor"   # wholesale distributor — supplies hotel/flight/package inventory
    ADMIN = "admin"               # platform staff — verifies partners, moderates listings/bookings
    SUPER_ADMIN = "super_admin"   # full control — everything Admin can do, plus manages Admin accounts


class BookingStatus(str, enum.Enum):
    PENDING = "pending"       # created, traveller details + payment not yet done
    CONFIRMED = "confirmed"   # payment successful
    CANCELLED = "cancelled"
    COMPLETED = "completed"   # trip has taken place


class PaymentStatus(str, enum.Enum):
    UNPAID = "unpaid"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), unique=True, index=True, nullable=False)
    phone = Column(String(20), nullable=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.CUSTOMER, index=True)

    # Only relevant for AGENT / DISTRIBUTOR roles
    company_name = Column(String(160), nullable=True)
    gstin = Column(String(20), nullable=True)
    is_verified = Column(Boolean, default=False)  # agents/distributors need admin verification

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Password reset
    reset_token = Column(String(255), nullable=True)
    reset_token_expires = Column(DateTime, nullable=True)

    listings = relationship("Listing", back_populates="owner")
    bookings = relationship("Booking", back_populates="customer")
    wishlist_items = relationship("WishlistItem", back_populates="customer")
    reviews = relationship("Review", back_populates="customer")


class ListingType(str, enum.Enum):
    HOTEL = "hotel"
    FLIGHT = "flight"
    PACKAGE = "package"
    TRAIN = "train"
    BUS = "bus"
    CAB = "cab"
    ACTIVITY = "activity"
    CRUISE = "cruise"
    HAJJ_UMRAH = "hajj_umrah"
    TRAVEL_INSURANCE = "travel_insurance"
    MONEY_EXCHANGE = "money_exchange"
    VISA = "visa"


class Listing(Base):
    """A sellable inventory item — hotel room, flight route, or holiday package.
    Created by an AGENT or DISTRIBUTOR account."""
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(Enum(ListingType), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    location = Column(String(160), nullable=True)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    rating = Column(Float, default=0.0)
    review_count = Column(Integer, default=0)
    image_url = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    owner = relationship("User", back_populates="listings")

    bookings = relationship("Booking", back_populates="listing")
    wishlisted_by = relationship("WishlistItem", back_populates="listing")
    reviews = relationship("Review", back_populates="listing")


class Booking(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    listing_id = Column(Integer, ForeignKey("listings.id"), nullable=False)
    travellers = Column(Integer, default=1)
    travel_date = Column(DateTime, nullable=True)
    status = Column(Enum(BookingStatus), default=BookingStatus.PENDING, index=True)
    total_amount = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Traveller details — filled during the booking flow, before payment
    traveller_name = Column(String(120), nullable=True)
    traveller_email = Column(String(160), nullable=True)
    traveller_phone = Column(String(20), nullable=True)

    # Payment
    payment_status = Column(Enum(PaymentStatus), default=PaymentStatus.UNPAID, index=True)
    payment_reference = Column(String(64), nullable=True)
    payment_card_last4 = Column(String(4), nullable=True)
    payment_failure_reason = Column(String(255), nullable=True)
    paid_at = Column(DateTime, nullable=True)

    customer = relationship("User", back_populates="bookings")
    listing = relationship("Listing", back_populates="bookings")


class WishlistItem(Base):
    __tablename__ = "wishlist_items"
    __table_args__ = (UniqueConstraint("customer_id", "listing_id", name="uq_wishlist_customer_listing"),)

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    listing_id = Column(Integer, ForeignKey("listings.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("User", back_populates="wishlist_items")
    listing = relationship("Listing", back_populates="wishlisted_by")


class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    listing_id = Column(Integer, ForeignKey("listings.id"), nullable=False)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    rating = Column(Integer, nullable=False)  # 1–5
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("User", back_populates="reviews")
    listing = relationship("Listing", back_populates="reviews")


class Notification(Base):
    """In-app notifications for a user — booking confirmations, verification updates, etc."""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class OtpCode(Base):
    """One-time codes for mobile OTP login. Stored in the same SQLite database
    as everything else — no separate service needed for this starter."""
    __tablename__ = "otp_codes"

    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(20), nullable=False, index=True)
    role = Column(Enum(UserRole), nullable=False)
    code = Column(String(6), nullable=False)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
