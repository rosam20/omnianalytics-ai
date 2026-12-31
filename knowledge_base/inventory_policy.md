# Inventory Management Policy

## Reorder Point
A product should be reviewed for replenishment when available stock is at or below its configured reorder level. The reorder level is a planning threshold, not an automatic purchase order.

## Lead-Time Coverage
Planners should compare current stock with expected demand during supplier lead time (computed over a rolling 30-day demand window anchored to the latest order snapshot). If days of inventory cover is less than or equal to supplier lead time, the item must be classified as High Stockout Risk and escalated promptly.

## Overstock Review
Inventory exceeding 4x the product's reorder threshold should be reviewed for inter-warehouse transfer, targeted promotion, or reduced purchasing. Never dispose of stock based solely on an automated recommendation.

## Human Approval
Any purchase order, supplier communication, stock adjustment, or financial commitment requires review and approval by an authorized employee. This analytics copilot is strictly advisory and read-only.
