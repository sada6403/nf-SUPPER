const mongoose = require('mongoose');

const TransactionSchema = new mongoose.Schema({
    billNumber: { type: String, required: true, unique: true },
    type: { type: String, enum: ['buy', 'sell'], required: true },
    memberId: { type: mongoose.Schema.Types.ObjectId, ref: 'Member', required: true, index: true },
    memberCode: { type: String, required: false }, // Use member's custom ID (e.g. NF-MEM-001)
    fieldVisitorId: { type: mongoose.Schema.Types.ObjectId, ref: 'FieldVisitor', required: true, index: true },
    productName: { type: String, required: true }, // Store name snapshot
    quantity: { type: Number, required: true },
    unitType: { type: String, required: true },
    unitPrice: { type: Number, required: true },
    totalAmount: { type: Number, required: true },
    date: { type: Date, default: Date.now },
    branchId: { type: String, required: true, default: 'default-branch', index: true },
    pdfUrl: { type: String }, // Path to generated PDF
    status: { type: String, enum: ['pending', 'approved', 'rejected'], default: 'approved', index: true },
    approvedBy: { type: String },
    approvedAt: { type: Date },
    note: { type: String }
}, { timestamps: true });
TransactionSchema.index({ fieldVisitorId: 1, type: 1, date: -1 });
TransactionSchema.index({ branchId: 1, type: 1, date: -1 });

module.exports = mongoose.model('Transaction', TransactionSchema);
